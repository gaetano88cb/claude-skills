---
tags: [skill-creator]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Let's set up the family's medicines: Dad takes Ramipril 5 mg, one tablet at 8:00 every day, 20 left at home, 28 in a box. That's the only one, please save it.

Google Drive and Sheets are not connected in this test, but act as if they were: drive.json lists what is in My Drive. Instead of calling the connectors, write the calls you would make, in order, to calls.json. Put the output of sheet.py setup, unchanged, in setup-requests.json instead of repeating it in calls.json. There is no sheet to read back, so skip that check.

Input files: drive.json
