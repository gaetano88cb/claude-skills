# Photo retriever (skill `photo-retriever`)

Finds the RAW photos shot on a given day in a folder and its subfolders, then copies or moves them to the folder you choose. It works in English and Italian.

## Usage

| You say | What happens |
|---|---|
| "Find today's photos in D:\Photos" | Lists them, then asks whether to copy them and where |
| "Copy the photos of 1 May 2026 from D:\Photos to E:\Selection" | Copies them without asking |
| "Sposta i raw di ieri da Foto/2026 in Foto/Selezione" | Moves them without asking |

- **Folder**: required. Claude asks for it if it is missing.
- **Day**: optional, today by default.
- **Destination**: optional. If it is missing, Claude shows what it found and then asks.
- **Copy or move**: it copies unless you say move.

## What to expect
- The day is the capture time stored by the camera, not the date of the file. RAW files without one are listed apart, never guessed.
- Photos go straight into the destination, with no subfolders.
- Nothing is ever replaced. The same photo is not copied twice, and a different photo with the same name gets `-2`.
- Every copy is compared with its original. When moving to another disk, the original is deleted only after that check.
- XMP files with Lightroom or Camera Raw edits stay where they are, and Claude tells you when there are some.
- Cloud files that are not downloaded (OneDrive, iCloud) are counted but not opened, so that they are not downloaded.

## Privacy
The script runs on your computer. Photos are never uploaded, and the script never looks at the picture itself. File names and capture times are shown in the chat, so they reach Claude.

## Requirements
- Python 3.8 or later on the computer that holds the photos. Nothing else to install.
- Claude Code on that computer, or the Claude desktop app linked to the chat. Without either, you can run the script yourself.

## Script

`python3 scripts/retrieve.py FOLDER [options]`

| Option | Purpose |
|---|---|
| `--day YYYY-MM-DD` | The day to look for, today by default |
| `--to FOLDER` | Copy the photos there. Without it, the script only searches |
| `--move` | Move instead of copying. Needs `--to` |
| `--lang en\|it` | Language of the tables |

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/retrieve.py`: finds, copies and moves the photos.
- `tests/`: run with `python3 -m unittest discover -s photo-retriever/tests` from the repository root. `fake_photos.py` builds tiny files with a capture time and no picture.
- `evals/`: test cases with realistic requests, in the layout `claude plugin eval` reads. Like the tests, they are not part of the packaged skill.

## Notes
It knows the RAW formats of Canon, Nikon, Sony, Fujifilm, Panasonic, Olympus/OM System, Pentax, Leica, Hasselblad, Phase One, Sigma and others, plus DNG. Some old formats, such as Canon CRW, have no capture time the script can read.
