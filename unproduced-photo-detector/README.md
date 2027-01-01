# Unproduced photo detector (skill `unproduced-photo-detector`)

Finds the RAW photos in a folder that you never produced, meaning those with no matching JPG, TIFF, HEIC or other exported image. It also shows the RAW photos with more than one produced image. It works in English and Italian.

## Privacy
- Everything runs on your computer. Photos are never uploaded, and the script never looks at the picture itself: it reads names and, when needed, metadata such as the capture time.
- File names stay on your computer too. Claude sees only the counts, unless you ask for the names in the chat.
- The report is a single HTML file that makes no network requests. Your browser is told to block them.
- Photos are only read: nothing is changed, moved or deleted.

## The report
The script writes `unproduced-photos.html` in the photo folder, with these tables:

| Table | What it holds |
|---|---|
| **Never produced** | RAW files with no produced image. It comes first and stands out, with a button to copy the list |
| More than one image | RAW files with several images, each with its folder and size |
| To check by eye | Uncertain cases, such as an image with the same name taken on another day |
| Images without a RAW | Everything left over, collapsed |

## How it matches
- It looks in the folder and all its subfolders, so `RAW/` and `export/` can be separate.
- **Names first.** `IMG_0001.CR3` matches `IMG_0001.jpg`, `IMG_0001-2.jpg` and `Wedding_IMG_0001_web.jpg`.
- **Then metadata**, for renamed exports and for cameras whose counter restarted, leaving two photos with the same name.
- **Camera JPEGs don't count.** With RAW+JPEG shooting, the JPEG made by the camera is not a produced photo, so the RAW is still listed, with a note.
- A RAW and its DNG version count as one photo.

It knows the RAW formats of Canon, Nikon, Sony, Fujifilm, Panasonic, Olympus/OM System, Pentax, Leica, Hasselblad, Phase One, Sigma and others, plus DNG.

## Requirements
- Python 3.8 or later on the computer that holds the photos. Nothing else to install.
- Claude Code on that computer, or the Claude desktop app linked to the chat. Without either, you can run the script yourself.

## Usage

| You say | What happens |
|---|---|
| "Which RAW files in D:\Photos\Norway are still to edit?" | Writes the report and tells you how many |
| "Quali raw non ho ancora prodotto in Foto/2026?" | The same, in Italian |
| "...and list them here" | Also shows the tables in the chat, so the file names reach Claude |

## Script

`python3 scripts/detect.py FOLDER [options]`

| Option | Purpose |
|---|---|
| `-o FILE` | Write the report somewhere else |
| `--lang en\|it` | Language of the report |
| `--no-metadata` | Compare names only: faster on very large or network folders |
| `--names` | Also print the tables, with file names |

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/detect.py`: does the matching and writes the report.
- `tests/`: run with `python3 -m unittest discover -s unproduced-photo-detector/tests` from the repository root. `fake_photos.py` builds tiny files with metadata and no picture.
- `evals/`: test cases with realistic requests, in the layout `claude plugin eval` reads. They are not part of the packaged skill.

## Notes
- If exports are renamed **and** stripped of metadata, nothing links them to their RAW: the RAW is listed as never produced.
- Some RAW formats, such as the old Canon CRW, carry no capture time the script can read. They are matched by name only.
- Cloud files that are not downloaded (OneDrive, iCloud) are matched by name only, so that they are not downloaded.
