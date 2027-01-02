---
name: photo-retriever
description: Finds the RAW photos shot on a given day (today if no day is given) in a folder on the user's computer and its subfolders, then copies them, or moves them if asked, to a destination folder, in English or Italian. Goes by the capture time stored by the camera, without uploading any photo. Use it whenever the user wants the photos or RAW files of a day, asks to collect, retrieve, copy or move the shots of today, yesterday or a date, even without naming the skill. Also in Italian - "trova le foto di oggi", "recupera i raw di ieri", "copia le foto del 15 agosto in D:/Selezione", "sposta gli scatti di sabato", "quali foto ho scattato il 3 maggio?". Not for finding RAW files still to edit or export (that is unproduced-photo-detector), not for JPGs or videos, and not for searching photos by what they show.
---

# Photo retriever

Collects the RAW photos shot on one day. A script does the work on the user's computer.
Reply in the user's language.

## 1. Read the request

| Input | If missing |
|---|---|
| **Folder** to search | Ask for it. Never pick one yourself |
| **Day** | Today, in the user's time zone |
| **Destination** folder | Search first, then ask (step 4) |
| **Copy or move** | Copy. Move only if the user said move, *sposta* or similar |

Turn the day into `YYYY-MM-DD` and always pass it: the computer's shell may be in another
time zone. "Saturday" is the last one gone by. In Italian, `03/05` is 3 May; in English,
ask if the order of day and month is unclear. The script takes one day: for several, run
it once per day.

## 2. Get to the folders

The photos never leave the computer, and nobody opens them: only file names and capture
times reach the chat. So run the script **on the computer that holds the photos**, and
don't upload, attach or stage photos to run it elsewhere.

- **Claude is running on that computer** (Claude Code, for example): go on.
- **The computer is linked to this session**: ask for access to the folder, and to the
  destination if it is elsewhere, with the tool for it. Then use the shell that runs on
  the computer, with the paths as that shell sees them. Copy `scripts/retrieve.py` there
  first, into the shell's own working folder rather than among the photos. It is a
  single file that needs only Python 3.
- **There is no way to reach the computer**: don't ask for the photos. Send the user
  `scripts/retrieve.py` and the command to run: `python3 retrieve.py "/path/to/folder"
  --day 2026-05-01` (`py retrieve.py "C:\path\to\folder" --day 2026-05-01` on Windows).

## 3. Run the script

```
python3 <skill-folder>/scripts/retrieve.py "FOLDER" --day 2026-05-01 --lang it
```

| The request | Add |
|---|---|
| has no destination | nothing: it only searches |
| has a destination | `--to "DESTINATION"`, straight away and without asking |
| has a destination and says move | `--to "DESTINATION" --move` |

`--lang` is `it` or `en`. The photos go straight into the destination, with no subfolders.
It creates the destination if only its last folder is missing. On thousands of files or
a network drive it can take minutes.

## 4. Reply

**After a search**, give the number found in bold, the script's table, the notes that
apply, and last the question, which asks for the destination too:

> **Ho trovato 2 foto RAW del 1 maggio 2026** (58 MB).
>
> | File RAW | Scattata |
> |---|---|
> | matrimonio/IMG_4204.CR3 | 10:04:11 |
> | matrimonio/IMG_4207.CR3 | 10:07:32 |
>
> Vuoi che le copi? Se sì, in quale cartella?

If the answer names a folder, that is the yes: run again with `--to`. If it is only yes,
ask which folder. If it says move, add `--move`.

**After a copy or a move**, say how many photos were copied or moved and where, then only
the notes that apply. Leave out the table unless something failed.

> Ho copiato 2 foto RAW del 1 maggio 2026 in `D:\Selezione`. Gli originali sono ancora al
> loro posto.

Notes, one short line each, only when the number isn't 0 or the answer is yes:

- `no_capture_date`: RAW files whose day is unknown. They are listed and were not copied.
- `not_downloaded`: cloud files that are not on the computer, so they were not checked.
- `unreadable`: files or folders that could not be opened.
- `destination_created`: the folder didn't exist and was created. Worth saying, in case
  of a typing mistake.
- `already_there`: the same photo was in the destination, so it was not copied again.
- `renamed`: another file had that name, so the photo got `-2` or a higher number.
- `failed`: show the table with the reasons.
- `xmp_left_behind`: Lightroom or Camera Raw edits saved next to the RAW files. The
  script leaves them where they are. After a move the edits no longer follow the photo,
  so say it clearly.

**Nothing found**: don't ask about copying. Mention `nearest_days`, the days closest to
that one with photos. If `raw_photos` is 0, check the path with the user.

If the script stops with an error (folder not found, not enough space), nothing was
copied: say why and ask for what is missing.

## 5. Moving

An original is deleted only once its copy is identical byte by byte, and files already in
the destination are never replaced.

`originals_not_deleted` not 0 means that the copies are fine but the originals are still
there. On a linked computer the shell probably needs permission to delete: ask for it with
the tool for it, then run the same command again, which finishes the job. If the user says
no, say that the photos are now in both places. Never delete photos in any other way.
