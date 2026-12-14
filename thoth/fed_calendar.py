"""Public FOMC schedule and statement updates. Independent of trading state."""
import calendar
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from datetime import datetime
from html.parser import HTMLParser
import re
import time
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

FED = 'https://www.federalreserve.gov'
CALENDAR = FED + '/monetarypolicy/fomccalendars.htm'
NY = ZoneInfo('America/New_York')
log = logging.getLogger(__name__)
MONTHS = {name.lower(): i for i in range(1, 13)
          for name in (calendar.month_name[i], calendar.month_abbr[i])}


class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.capture = None
        self.fragments = []
        self.fields = []

    def handle_starttag(self, tag, attrs):
        if self.capture:
            return
        classes = dict(attrs).get('class', '').split()
        kind = ('month' if 'fomc-meeting__month' in classes else
                'date' if 'fomc-meeting__date' in classes else
                'heading' if tag in ('h2', 'h3', 'h4', 'h5') or 'panel-heading' in classes else None)
        if kind:
            self.capture = (tag, kind)
            self.fragments = []

    def handle_data(self, data):
        if self.capture:
            self.fragments.append(data)

    def handle_endtag(self, tag):
        if self.capture and self.capture[0] == tag:
            self.fields.append((self.capture[1], ' '.join(''.join(self.fragments).split())))
            self.capture = None


def meeting_dates(html):
    parser = CalendarParser()
    parser.feed(html)
    year = month_text = None
    meetings = set()
    for kind, text in parser.fields:
        if kind == 'heading':
            match = re.search(r'\b(20\d{2})\s+FOMC\s+Meetings\b', text, re.I)
            if match:
                year, month_text = int(match[1]), None
        elif kind == 'month':
            month_text = text
        elif year and month_text:
            # Keep only regularly scheduled meeting rows with a numeric date.
            day = re.fullmatch(r'\d{1,2}(?:\s*[-–]\s*(\d{1,2}))?\s*\*?', text)
            month = MONTHS.get(month_text.split('/')[-1].strip().lower())
            month_text = None
            if day and month:
                number = int(day[1] or re.match(r'\d+', text)[0])
                meetings.add(datetime(year, month, number, 14, tzinfo=NY))
    if not meetings:
        raise ValueError('No scheduled FOMC meetings recognized')
    return sorted(meetings)


def target_range(html):
    parser = TextParser()
    parser.feed(html)
    text = ' '.join(' '.join(parser.parts).split()).translate(str.maketrans('‐‑–−⁄', '----/'))
    if not re.search(r'Federal Reserve issues FOMC statement', text, re.I):
        return None
    number = r'(\d+(?:\.\d+|[- ]\d+/\d+|[¼½¾])?)'
    match = re.search(r'target range for the federal funds rate.{0,140}?'
                      r'\b(?:at|to)\s+' + number + r'\s+to\s+' + number + r'\s+percent',
                      text, re.I)
    return f'{match[1]} to {match[2]}%' if match else None


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def fetch(url):
    request = Request(url, headers={'User-Agent': 'THOTH/1.0 (public FOMC calendar reader)'})
    with urlopen(request, timeout=8) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError('Fed response exceeds size limit')
    return data.decode('utf-8', errors='replace')


class FedCalendar:
    """Cache the last good public schedule and verified decisions across restarts."""

    def __init__(self, fetch_page=fetch, clock=time.time, cache_path=None):
        self.fetch = fetch_page
        self.clock = clock
        self.meetings = []
        self.calendar_checked = None
        self.calendar_retry = 0
        self.statement_retry = {}
        self.statements = {}
        self.cache_path = Path(cache_path) if cache_path else None
        self._load()

    def _load(self):
        if not self.cache_path:
            return
        try:
            data = json.loads(self.cache_path.read_text(encoding='utf-8'))
            checked = int(data['checked_at'])
            if not 0 < checked <= self.clock():
                raise ValueError('Invalid cache timestamp')
            meetings = sorted(datetime.fromtimestamp(int(stamp), NY) for stamp in data['meetings'])
            if not meetings:
                raise ValueError('Empty cached schedule')
            statements = {}
            for stamp, rate in data['statements'].items():
                if not isinstance(rate, str) or not re.fullmatch(r'[0-9¼½¾ ./-]+ to [0-9¼½¾ ./-]+%', rate):
                    raise ValueError('Invalid cached rate')
                meeting = datetime.fromtimestamp(int(stamp), NY)
                statements[meeting] = self._decision(meeting, rate)
            self.meetings, self.calendar_checked, self.statements = meetings, checked, statements
            self.calendar_retry = checked + 86400
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            log.warning('Fed calendar cache could not be read; refreshing from source.')

    def _save(self):
        if not self.cache_path or self.calendar_checked is None:
            return
        data = {
            'checked_at': self.calendar_checked,
            'meetings': [int(meeting.timestamp()) for meeting in self.meetings],
            'statements': {int(meeting.timestamp()): value['target_range']
                           for meeting, value in self.statements.items()},
        }
        temporary = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.cache_path.parent,
                                    prefix='.fed-calendar-', delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(data, stream)
            os.replace(temporary, self.cache_path)
        except OSError:
            log.warning('Fed calendar cache could not be saved.')
        finally:
            if temporary:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def _statement_url(meeting):
        return FED + f'/newsevents/pressreleases/monetary{meeting:%Y%m%d}a.htm'

    def _decision(self, meeting, rate):
        return {'target_range': rate, 'url': self._statement_url(meeting),
                'release': int(meeting.timestamp())}

    def update(self):
        now = self.clock()
        if now >= self.calendar_retry:
            try:
                self.meetings = meeting_dates(self.fetch(CALENDAR))
                self.calendar_checked = now
                self.calendar_retry = now + 86400
                self.statements = {meeting: value for meeting, value in self.statements.items()
                                   if now - meeting.timestamp() <= 366 * 86400}
                self._save()
            except (OSError, ValueError):
                self.calendar_retry = now + 900
        recent = self._recent(now)
        if recent and recent not in self.statements and now >= self.statement_retry.get(recent, 0):
            self.statement_retry[recent] = now + (60 if now - recent.timestamp() < 3600 else 3600)
            # Verify the page is an FOMC statement before using its wording.
            url = self._statement_url(recent)
            try:
                rate = target_range(self.fetch(url))
                if rate:
                    self.statements[recent] = self._decision(recent, rate)
                    self._save()
            except (OSError, ValueError):
                pass

    def _recent(self, now):
        return next((meeting for meeting in reversed(self.meetings)
                     if 0 <= now - meeting.timestamp() <= 90 * 86400), None)

    def snapshot(self):
        now = self.clock()
        recent = self._recent(now)
        upcoming = next((m for m in self.meetings if m.timestamp() > now), None)
        checked = self.calendar_checked
        return {
            'status': 'unavailable' if checked is None else 'stale' if now - checked > 90000 else 'current',
            'checked_at': checked,
            'calendar_url': CALENDAR,
            'next_release': int(upcoming.timestamp()) if upcoming else None,
            'last_release': int(recent.timestamp()) if recent else None,
            'decision': self.statements.get(max(self.statements)) if self.statements else None,
        }
