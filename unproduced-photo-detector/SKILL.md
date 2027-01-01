---
name: unproduced-photo-detector
description: Finds the RAW photos in a folder on the user's computer that were never produced, meaning developed or exported to JPG, TIFF, HEIC or another image format, and the RAW photos with more than one produced image. Compares file names first and metadata when needed, entirely on the computer, and writes a clear table report, in English or Italian. Use it whenever the user wants to know which RAW files are still to edit, develop or export, asks to match or compare RAW files with JPGs, or looks for duplicate exports of the same shot, even without naming the skill. Also in Italian - "quali raw non ho ancora prodotto", "quali foto devo ancora sviluppare", "raw senza jpg", "confronta raw e jpg", "foto non postprodotte", "jpg doppi dello stesso raw". Not for editing, converting, rating or tagging photos, and not for finding photos that look alike.
---

# Unproduced photo detector

Answers one question: which RAW photos in this folder still have to be produced?
A script does the matching and writes the report. Reply in the user's language.

## Privacy comes first

The user wants nothing about the photos to leave the computer. Anything a command
prints, and any file opened here, reaches the model on a server. So:

- Run the script **on the computer that holds the photos**. Don't upload, attach or
  stage photos to run it elsewhere.
- Don't list the folder, and don't open the report. Both are full of file names.
  The script prints only counts, and those are enough for the reply.
- Never open a photo or look at its content.

If the user asks to see the names in the chat, say in one line that the file names
(not the photos) would then be sent to Claude, and use `--names` once they agree.
A request that already says so is an agreement.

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

`--lang` is `it` or `en`. It looks in the folder and all its subfolders, and only
reads the photos. The report is `unproduced-photos.html` in that folder; use
`-o FILE` if the user wants it elsewhere or the folder is read-only.

On tens of thousands of files, or a slow network drive, reading the metadata can take
minutes. `--no-metadata` is faster, but misses renamed exports and can't tell apart
two shots with the same name, so say so if you use it.

## 3. Reply

Keep it to a few lines, with the unproduced photos first, in bold:

> **37 RAW su 412 non sono mai stati prodotti.**
>
> | | |
> |---|---|
> | Con più di un'immagine | 12 |
> | Da controllare a occhio | 3 |
>
> L'elenco è in `unproduced-photos.html`, nella cartella delle foto: si apre con un
> doppio clic. Foto e nomi dei file sono rimasti sul tuo computer.

Leave out rows that are zero. Then add, only if it applies:

- `of_which_camera_jpeg_only`: these have a JPEG, but the camera made it together
  with the RAW, so they count as unproduced. Worth saying, because the user will see
  the JPEG there.
- `to_check`: the script couldn't decide and the user has to look. Don't add them to
  the unproduced.
- `images_without_raw` and `unreadable`: one short line.
- `raw_without_capture_date` close to `raw_photos`: the matching relied on names only.

If `raw_photos` is 0, check the path with the user before saying that nothing is
missing.

Offer nothing that deletes or moves files: a second image of the same RAW is often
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
