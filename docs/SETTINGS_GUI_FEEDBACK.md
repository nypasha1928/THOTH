# Settings selection and save feedback

Clicking a coin name or its checkbox now toggles that coin's draft trading selection. The complete label is one accessible control; it does not open a chart or leave Settings. Chart-page navigation remains separate.

Both native Save selection and Save settings buttons are disabled and dimmed when the form matches the saved configuration. Changes enable them; returning to the saved values dims them again. While a request runs they display Saving…. Only a confirmed response renders the saved configuration and saved labels. Rejected saves retain the draft and allow retry. The existing shared save operation still saves strategy settings and the active symbol list together.

The native live account acknowledgment and activation checks are unchanged. Lab and customer Review implement automatic simulated-account acknowledgment separately; that behavior is not in this shared native change.

Validation uses the integrated Lab browser fixture to exercise label clicks without navigation, server-confirmed saved values, both button states and rejected-save retry. A native supervisor regression verifies that an unacknowledged account still cannot activate. See the Lab and customer Review branches for their simulation-specific tests and browser evidence. No deployed service is modified by these checks.
