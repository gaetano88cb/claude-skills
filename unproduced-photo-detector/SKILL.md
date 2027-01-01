---
name: unproduced-photo-detector
description: Finds the RAW photos in a folder on the user's computer that were never produced, meaning developed or exported to JPG, TIFF, HEIC or another image format, and the RAW photos with more than one produced image. Compares file names first and metadata when needed, without uploading any photo, and shows clear tables in the chat, in English or Italian. Use it whenever the user wants to know which RAW files are still to edit, develop or export, asks to match or compare RAW files with JPGs, or looks for duplicate exports of the same shot, even without naming the skill. Also in Italian - "quali raw non ho ancora prodotto", "quali foto devo ancora sviluppare", "raw senza jpg", "confronta raw e jpg", "foto non postprodotte", "jpg doppi dello stesso raw". Not for editing, converting, rating or tagging photos, and not for finding photos that look alike.
---

# Unproduced photo detector

Answers one question: which RAW photos in this folder still have to be produced?
A script does the matching, and the results are shown in the chat. Reply in the user's language.

## Privacy

The photos never leave the computer. Their file names do reach the model, because the
results are shown in the chat.

- Run the script **on the computer that holds the photos**. Don't upload, attach or
  stage photos to run it elsewhere.
- Never open a photo or look at its content.
- If the user says that the names must stay on the computer too, add `--no-names` to
  every run, don't list the folder or open the report, and reply with the counts only.

## 1. Get to the folder

The user gives the folder. If they didn't, ask which one.

- **Claude is running on that computer** (Claude Code, for example): go on.
- **The computer is linked to this session**: ask for access to that folder with the
  tool for it, then use the shell that runs on the computer. Copy
  `scripts/detect.py` there first, into the shell's own working folder rather than
  among the photos. It is a single file that needs only Python 3.
- **There is no way to reach the computer**: don't ask for the photos. Send the user
  `scripts/detect.py` and the command to run, which opens nothing but their folder:
  `python3 detect.py "/path/to/folder"` (`py detect.py "C:\path\to\folder"` on Windows).

## 2. Run the script

```
python3 <skill-folder>/scripts/detect.py "FOLDER" --lang it
```

`--lang` is `it` or `en`. It looks in the folder and all its subfolders, only reads the
photos and writes no file. It prints the counts, then the tables.

On tens of thousands of files, or a slow network drive, reading the metadata can take
minutes. `--no-metadata` is faster, but misses renamed exports and can't tell apart
two shots with the same name, so say so if you use it.

## 3. Reply in the chat

The reply has these parts, in this order:

1. The number of unproduced photos, in bold.
2. The script's tables, with every row it printed.
3. The notes below that apply.
4. Always last, the question whether to save the report in the folder too.

> **3 RAW su 412 non sono mai stati prodotti.**
>
> | File RAW | Scattata |
> |---|---|
> | **RAW/IMG_4204.CR3** | 2026-05-01 10:04 |
> | **RAW/IMG_4207.CR3** | 2026-05-01 10:07 |
> | **RAW/IMG_4211.CR3** | 2026-05-01 10:11 |
>
> Le foto sono rimaste sul tuo computer; qui sono arrivati solo i nomi dei file.
>
> Vuoi che salvi l'elenco anche nella cartella delle foto?

The script prints at most 100 rows per table and then how many are left: repeat that
number, and say that the saved report has them all.

Notes:

- `of_which_camera_jpeg_only`: these have a JPEG, but the camera made it together
  with the RAW, so they count as unproduced. Worth saying, because the user will see
  the JPEG there.
- `to_check`: the script couldn't decide and the user has to look. Don't add them to
  the unproduced.
- `images_without_raw` and `unreadable`: one short line.
- `raw_without_capture_date` close to `raw_photos`: the matching relied on names only.

If `raw_photos` is 0, check the path with the user before saying that nothing is
missing.

## 4. Save only after a yes

Save when the user says yes to the question, or had already asked for the file (then
skip the question and say where it is). Run the same command again with
`--save --no-names`. It writes `unproduced-photos_DATE_TIME.html` in the folder, such as
`unproduced-photos_2027-01-01_16-19-05.html`, so every run keeps its own report. For
another place or a read-only folder, add `-o OTHER_FOLDER`.

The shell of a linked computer may be set to UTC. Put the user's time zone before the
command, so that the name has their time: `TZ=Europe/Rome python3 ...`.

Say in one line what the file is called and where it is. Then look at `earlier_reports`:

- **0**: nothing to add.
- **1 or more**: end by asking whether to delete them, with the number.

> Ho salvato `unproduced-photos_2027-01-01_16-19-05.html` nella cartella delle foto: si
> apre con un doppio clic.
>
> Ci sono anche 2 elenchi di esecuzioni precedenti. Vuoi che li elimini e tenga solo
> quest'ultimo?

## 5. Clean up only after a yes

```
python3 <skill-folder>/scripts/detect.py "FOLDER" --clean
```

It deletes the earlier reports in that folder and keeps the latest; it touches no other
file. Add the same `-o OTHER_FOLDER` if the reports are there. Say how many were deleted.

If `not_deleted` isn't 0 on a linked computer, its shell probably needs permission to
delete: ask for it with the tool for it, then run the command again. If the user says
no, leave the files where they are and say so.

Never delete or move photos, and don't offer to: a second image of the same RAW is often
wanted, such as a black and white version.

## How the matching works

Only needed if the user asks why a photo is where it is.

1. **Name.** The image has the RAW's name, alone or with something added:
   `IMG_0001.jpg`, `IMG_0001-2.jpg`, `Wedding_IMG_0001_web.jpg`. If the RAW's name is
   just a short number, the capture time must agree too.
2. **Metadata**, when the name isn't enough. Two RAW files with the same name are told
   apart by capture time, then by nearest folder. A renamed export is recognised by the
   RAW name that Adobe programs write in it, or by the same capture time and camera.
3. **Doubts are shown, not guessed**: same name but another day, or several RAW files
   from the same second of a burst.

A RAW and its DNG version count as one photo.
