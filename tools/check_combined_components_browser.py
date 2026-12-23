"""Current OB-only profile browser check; original evidence remains in Git history."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).with_name('check_ob_schedule_profiles_browser.py')),run_name='__main__')
