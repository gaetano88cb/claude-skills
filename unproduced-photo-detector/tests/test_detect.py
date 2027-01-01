import contextlib
import io
import json
import sys
import tempfile
import unicodedata
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]

import detect  # noqa: E402
from fake_photos import jpg, raw, write  # noqa: E402

T1, T2, LATER = "2026:05:01 10:00:00", "2026:05:01 10:00:05", "2026:09:20 18:30:00"


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def check(self, unproduced=(), duplicates=(), review=(), orphans=(), **options):
        result = detect.analyse(str(self.root), **options)

        def names(key):
            return sorted(Path(s.main.folder, s.main.name).as_posix() for s in result[key])
        self.assertEqual(names("unproduced"), sorted(unproduced))
        self.assertEqual(names("duplicates"), sorted(duplicates))
        self.assertEqual(names("review"), sorted(review))
        self.assertEqual(sorted(i.name for i in result["orphans"]), sorted(orphans))
        return result


class Names(Base):
    def test_same_folder_and_subfolders(self):
        raw(self.root / "IMG_0001.CR3")
        raw(self.root / "RAW/IMG_0002.NEF")
        raw(self.root / "IMG_0003.ARW")
        jpg(self.root / "IMG_0001.JPG")
        jpg(self.root / "export/web/img_0002.jpg")
        self.check(unproduced=["IMG_0003.ARW"])

    def test_every_raw_format(self):
        for extension in detect.RAW:
            write(self.root / f"{extension}_001.{extension.upper()}")
        self.check(unproduced=[f"{x}_001.{x.upper()}" for x in detect.RAW])

    def test_suffixes_and_prefixes(self):
        for n in range(1, 7):
            raw(self.root / f"IMG_000{n}.CR3", f"2026:05:01 10:00:0{n}")
        for n, name in enumerate(["IMG_0001-2", "IMG_0002 (1)", "IMG_0003_edit",
                                  "Wedding_IMG_0004", "IMG_0005b", "IMG_00061"], 1):
            jpg(self.root / f"{name}.jpg", None, model="")
        self.check(unproduced=["IMG_0006.CR3"], orphans=["IMG_00061.jpg"])

    def test_longest_name_wins(self):
        raw(self.root / "IMG_0001.CR3", T1)
        raw(self.root / "IMG_0001-2.CR3", T2)
        jpg(self.root / "IMG_0001-2.jpg", T2)
        self.check(unproduced=["IMG_0001.CR3"])

    def test_adobe_rgb_underscore(self):
        raw(self.root / "_DSC1234.NEF")
        jpg(self.root / "DSC1234.jpg")
        self.check()

    def test_decomposed_accents(self):
        write(self.root / (unicodedata.normalize("NFD", "città 01") + ".dng"))
        write(self.root / (unicodedata.normalize("NFC", "città 01") + ".jpg"))
        self.check()

    def test_short_number_needs_the_capture_time(self):
        raw(self.root / "0012.NEF", T1)
        jpg(self.root / "Mario-0012.jpg", LATER)
        self.check(unproduced=["0012.NEF"], orphans=["Mario-0012.jpg"])
        jpg(self.root / "Mario-0012.jpg", T1)
        self.check()

    def test_duplicates(self):
        raw(self.root / "IMG_0001.CR3")
        for name in ("IMG_0001.jpg", "web/IMG_0001.jpg", "IMG_0001-bw.tif"):
            jpg(self.root / name)
        result = self.check(duplicates=["IMG_0001.CR3"])
        self.assertEqual(len(result["duplicates"][0].images), 3)

    def test_system_files_are_ignored(self):
        raw(self.root / "IMG_0001.CR3")
        write(self.root / "._IMG_0001.jpg")
        write(self.root / "@eaDir/IMG_0001.jpg")
        write(self.root / "x Previews.lrdata/IMG_0001.jpg")
        self.check(unproduced=["IMG_0001.CR3"])


class Metadata(Base):
    def test_restarted_counter(self):
        raw(self.root / "may/IMG_0001.CR3", T1)
        raw(self.root / "sept/IMG_0001.CR3", LATER)
        jpg(self.root / "export/IMG_0001.jpg", LATER)
        self.check(unproduced=["may/IMG_0001.CR3"])

    def test_restarted_counter_without_dates_uses_the_folder(self):
        for day in ("may", "sept"):
            write(self.root / day / "raw/IMG_0001.CR3")
        write(self.root / "may/jpg/IMG_0001.jpg")
        self.check(unproduced=["sept/raw/IMG_0001.CR3"])

    def test_undecidable_goes_to_review(self):
        write(self.root / "a/IMG_0001.CR3")
        write(self.root / "b/IMG_0001.CR3")
        write(self.root / "IMG_0001.jpg")
        self.check(review=["a/IMG_0001.CR3", "b/IMG_0001.CR3"])

    def test_same_name_another_day(self):
        raw(self.root / "IMG_0001.CR3", T1)
        jpg(self.root / "IMG_0001.jpg", LATER)
        self.check(review=["IMG_0001.CR3"])
        self.check(use_metadata=False)

    def test_time_zone_correction_is_still_a_match(self):
        raw(self.root / "IMG_0001.CR3", T1)
        jpg(self.root / "IMG_0001.jpg", "2026:05:01 19:00:00")
        self.check()

    def test_renamed_export_by_raw_name_in_xmp(self):
        raw(self.root / "IMG_0001.CR3")
        jpg(self.root / "Sunset.jpg", None, raw_name="IMG_0001.CR3")
        self.check()

    def test_renamed_export_by_capture_time(self):
        raw(self.root / "IMG_0001.CR3", T1)
        raw(self.root / "IMG_0002.CR3", T2)
        jpg(self.root / "Sunset.jpg", T1)
        self.check(unproduced=["IMG_0002.CR3"])

    def test_burst_is_not_guessed(self):
        raw(self.root / "IMG_0001.CR3", T1)
        raw(self.root / "IMG_0002.CR3", T1)
        jpg(self.root / "Goal.jpg", T1)
        self.check(review=["IMG_0001.CR3", "IMG_0002.CR3"])

    def test_burst_with_fractions_of_a_second(self):
        raw(self.root / "IMG_0001.CR3", T1, sub="10")
        raw(self.root / "IMG_0002.CR3", T1, sub="35")
        jpg(self.root / "Goal.jpg", T1, sub="35")
        self.check(unproduced=["IMG_0001.CR3"])

    def test_another_camera_at_the_same_second(self):
        raw(self.root / "IMG_0001.CR3", T1)
        jpg(self.root / "phone.jpg", T1, model="Phone")
        self.check(unproduced=["IMG_0001.CR3"], orphans=["phone.jpg"])

    def test_camera_jpeg_is_not_a_produced_image(self):
        raw(self.root / "IMG_0001.CR3")
        jpg(self.root / "IMG_0001.JPG", software="Firmware 1.2", maker=True)
        result = self.check(unproduced=["IMG_0001.CR3"])
        self.assertEqual(len(result["unproduced"][0].camera), 1)
        jpg(self.root / "export/IMG_0001.jpg")
        self.check()

    def test_raw_and_its_dng_are_one_shot(self):
        raw(self.root / "IMG_0001.CR3")
        raw(self.root / "dng/IMG_0001.dng")
        raw(self.root / "IMG_0001-Enhanced-NR.dng")
        self.check(unproduced=["IMG_0001.CR3"])
        jpg(self.root / "IMG_0001-Enhanced-NR.jpg")
        self.check()

    def test_damaged_files(self):
        write(self.root / "IMG_0001.CR2", b"II*\0\xff\xff\xff\xff")
        write(self.root / "IMG_0002.CR2", b"II*\0\x08\0\0\0\x05\0")
        write(self.root / "IMG_0002.jpg", b"\xff\xd8\xff\xe1")
        write(self.root / "other.psd", b"8BPS")
        self.check(unproduced=["IMG_0001.CR2"], orphans=["other.psd"])


class Output(Base):
    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            detect.main([str(self.root), *args])
        return out.getvalue()

    def counts(self, printed):
        return json.JSONDecoder().raw_decode(printed)[0]

    def test_shows_the_tables_and_writes_nothing(self):
        raw(self.root / "IMG_0001.CR3")
        raw(self.root / "IMG_0002.CR3", T2)
        jpg(self.root / "IMG_0002.jpg", T2)
        before = sorted(self.root.iterdir())
        printed = self.run_main("--lang", "it")
        counts = self.counts(printed)
        self.assertEqual((counts["raw_photos"], counts["never_produced"]), (2, 1))
        self.assertNotIn("report", counts)
        self.assertIn("## Mai prodotti (1)", printed)
        self.assertIn("**IMG_0001.CR3**", printed)
        self.assertEqual(sorted(self.root.iterdir()), before)

    def test_no_names_prints_only_counts(self):
        raw(self.root / "SecretPlace_01.CR3")
        printed = self.run_main("--no-names")
        self.assertNotIn("SecretPlace", printed)
        self.assertEqual(json.loads(printed)["never_produced"], 1)

    def reports(self):
        return sorted(p.name for p in self.root.glob("*.html"))

    def save(self, moment, *args):
        with mock.patch.object(detect, "now", return_value=datetime.fromisoformat(moment)):
            return json.loads(self.run_main("--save", "--no-names", *args))

    def test_save_puts_date_and_time_in_the_file_name(self):
        raw(self.root / "IMG_0001.CR3")
        counts = self.save("2027-01-01 16:19:05")
        name = "unproduced-photos_2027-01-01_16-19-05.html"
        self.assertEqual(Path(counts["report"]).name, name)
        self.assertEqual(counts["earlier_reports"], 0)
        page = (self.root / name).read_text(encoding="utf-8")
        self.assertIn("IMG_0001.CR3", page)
        self.assertIn("2027-01-01 16:19", page)

    def test_later_runs_keep_earlier_reports_and_count_them(self):
        write(self.root / "unproduced-photos.html", b"from an older version")
        self.assertEqual(self.save("2027-01-01 16:19:05")["earlier_reports"], 1)
        self.assertEqual(self.save("2027-01-02 09:00:00")["earlier_reports"], 2)
        self.assertEqual(len(self.reports()), 3)

    def test_an_existing_file_is_never_overwritten(self):
        write(self.root / "mine.html", b"mine")
        with self.assertRaises(SystemExit):
            self.run_main("-o", str(self.root / "mine.html"))
        self.assertEqual((self.root / "mine.html").read_bytes(), b"mine")

    def test_output_can_be_another_folder(self):
        other = self.root / "reports"
        other.mkdir()
        self.save("2027-01-01 16:19:05", "-o", str(other))
        self.assertEqual(self.reports(), [])
        self.assertEqual(self.save("2027-01-02 09:00:00", "-o", str(other))["earlier_reports"], 1)

    def test_clean_keeps_the_latest_report_and_every_other_file(self):
        others = ["unproduced-photos-notes.html", "unproduced-photos_mine.html", "album.html"]
        for name in others + ["unproduced-photos.html", "sub/unproduced-photos.html"]:
            write(self.root / name, b"x")
        raw(self.root / "IMG_0001.CR3")
        self.save("2027-01-01 16:19:05")
        self.save("2027-01-02 09:00:00")
        printed = json.loads(self.run_main("--clean"))
        self.assertEqual((printed["deleted"], printed["not_deleted"]), (2, 0))
        self.assertEqual(self.reports(),
                         sorted(others + ["unproduced-photos_2027-01-02_09-00-00.html"]))
        self.assertTrue((self.root / "sub/unproduced-photos.html").exists())
        self.assertTrue((self.root / "IMG_0001.CR3").exists())
        self.assertEqual(json.loads(self.run_main("--clean"))["deleted"], 0)

    def test_clean_reports_what_it_could_not_delete(self):
        for name in ("unproduced-photos.html", "unproduced-photos_2027-01-02_09-00-00.html"):
            write(self.root / name, b"x")
        with mock.patch("os.remove", side_effect=PermissionError):
            printed = json.loads(self.run_main("--clean"))
        self.assertEqual((printed["deleted"], printed["not_deleted"]), (0, 1))

    def test_long_tables_are_cut_and_say_so(self):
        for n in range(detect.MAX_ROWS + 5):
            write(self.root / f"IMG_{n:04}.CR3")
        printed = self.run_main()
        self.assertIn(f"({detect.MAX_ROWS + 5})", printed)
        self.assertEqual(printed.count("| **IMG_"), detect.MAX_ROWS)
        self.assertIn("5 more", printed)

    def test_report_is_offline_and_escaped(self):
        raw(self.root / "a&b <x> 01.CR3")
        self.run_main("--save", "--lang", "it")
        page = (self.root / self.reports()[0]).read_text(encoding="utf-8")
        self.assertNotRegex(page, r"https?://|src=|@import|url\(")
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("<x>", page)
        self.assertIn("Mai prodotti", page)

    def test_photos_are_unchanged(self):
        raw(self.root / "IMG_0001.CR3")
        before = (self.root / "IMG_0001.CR3").read_bytes()
        self.run_main("-o", str(self.root / "sub.html"))
        self.assertEqual((self.root / "IMG_0001.CR3").read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["IMG_0001.CR3", "sub.html"])

    def test_same_texts_in_both_languages(self):
        self.assertEqual(detect.TEXT["en"].keys(), detect.TEXT["it"].keys())

    def test_empty_folder(self):
        self.assertEqual(json.loads(self.run_main())["raw_photos"], 0)

    def test_script_has_no_network_modules(self):
        source = Path(detect.__file__).read_text(encoding="utf-8")
        self.assertNotRegex(source, r"import (socket|urllib|http|ssl|subprocess|requests)")


if __name__ == "__main__":
    unittest.main()
