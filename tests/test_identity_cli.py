#!/usr/bin/env python3
"""Tests for the sonic identity workflow. Every rule has a passing and a failing case."""

from __future__ import annotations

import array
import contextlib
import copy
import io
import itertools
import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import identity_cli as cli  # noqa: E402
import identity_synth as synth  # noqa: E402
import scorelib  # noqa: E402
from identity_sheet import pack  # noqa: E402
from install_machine import stage_profile_payload  # noqa: E402

EXAMPLES = ROOT / "examples" / "sonic-identity"
BRIEF = json.loads((EXAMPLES / "starlight" / "brief.json").read_text(encoding="utf-8"))


def brief_with(**changes):
    value = copy.deepcopy(BRIEF)
    value.update(changes)
    return value


class BriefTests(unittest.TestCase):
    def test_example_brief_passes(self):
        self.assertEqual(cli.brief_problems(BRIEF), [])

    def test_prose_about_people_is_not_a_style_request(self):
        self.assertEqual(cli.brief_problems(brief_with(audience="Builders who like Python, inspired by science")), [])

    def test_missing_fields_are_reported(self):
        value = brief_with()
        del value["audience"], value["length_limits"]
        value["traits"] = value["traits"][:2]
        text = " | ".join(cli.brief_problems(value))
        for expected in ("missing audience", "missing length_limits", "exactly three"):
            self.assertIn(expected, text)

    def test_names_voices_and_comparisons_are_rejected_with_a_rewrite_hint(self):
        for reference in ("in the style of Hans Zimmer", "like Daft Punk", "a Zimmer-esque swell",
                          "clone my favourite singer", "sounds like the netflix intro", "warm pads and Adele phrasing",
                          "inspired by a famous phone"):
            with self.subTest(reference=reference):
                problems = cli.brief_problems(brief_with(references=[reference]))
                self.assertTrue(problems)
                self.assertRegex(problems[0], "Rewrite")

    def test_line_breaks_cannot_add_score_headers(self):
        self.assertTrue(cli.brief_problems(brief_with(name="Name\n@tempo 300")))

    def test_social_clips_are_a_place(self):
        self.assertEqual(cli.brief_problems(brief_with(heard=["social"])), [])

    def test_out_of_range_short_limit_and_unknown_words_are_rejected(self):
        value = brief_with(length_limits={"full_max_seconds": 5, "short_max_seconds": 2.0})
        value["traits"][0] = {"trait": "quantum", "avoid": "cold"}
        value["instruments"] = {"wanted": ["mallet"], "ruled_out": ["mallet"]}
        text = " | ".join(cli.brief_problems(value))
        for expected in ("short_max_seconds", "unknown trait", "both wanted and ruled out"):
            self.assertIn(expected, text)

    def test_document_lists_every_word_the_brief_accepts(self):
        text = (ROOT / "docs" / "SONIC-IDENTITY.md").read_text(encoding="utf-8")
        for label, words in (("Traits", cli.CONFIG["traits"]), ("Avoid", cli.CONFIG["avoid"]),
                             ("Instruments", cli.CONFIG["voices"]), ("Heard", cli.PLACES)):
            self.assertIn(f"- {label}: {', '.join(words)}\n", text)


class ComposeRuleTests(unittest.TestCase):
    def test_every_trait_gives_an_audible_mode_and_three_to_seven_notes(self):
        for trait in cli.CONFIG["traits"]:
            others = [t for t in ("warm", "bold", "calm", "precise") if t != trait][:2]
            value = brief_with(traits=[{"trait": t, "avoid": "childish"} for t in (trait, *others)])
            with self.subTest(trait=trait):
                first = cli.candidates(value)[0]
                self.assertTrue(3 <= len(first["notes"]) <= 7)
                colour = cli.COLOUR_STEP.get(first["mode"])
                if colour is not None:
                    tonic = cli.midi_number(first["tonic"])
                    wanted = cli.MODES[first["mode"]][colour]
                    self.assertIn(wanted, [(cli.midi_number(n) - tonic) % 12 for n in first["notes"]])

    def test_words_to_avoid_limit_the_music(self):
        for seed in range(8):
            for item in cli.candidates(brief_with(seed=seed)):
                self.assertLessEqual(item["tempo"], 108)  # frantic
                self.assertGreaterEqual(item["tempo"], 88)  # solemn
                self.assertNotEqual(item["voice"], "bell")  # cold
                self.assertGreaterEqual(min(item["lengths"]), 2)

    def test_ruled_out_instrument_is_never_used(self):
        value = brief_with(instruments={"wanted": [], "ruled_out": ["pluck", "mallet"]})
        self.assertFalse({"pluck", "mallet"} & {c["voice"] for c in cli.candidates(value)})

    def test_contradictory_limits_stop(self):
        value = brief_with()
        value["traits"] = [{"trait": "warm", "avoid": "childish"}, {"trait": "bold", "avoid": "sleepy"},
                           {"trait": "calm", "avoid": "solemn"}]
        cli.constraints(value)
        original = cli.CONFIG["avoid"]["sleepy"]
        cli.CONFIG["avoid"]["sleepy"] = {"tempo_min": 200, "cover_not": ""}
        try:
            with self.assertRaisesRegex(ValueError, "contradict"):
                cli.constraints(value)
        finally:
            cli.CONFIG["avoid"]["sleepy"] = original

    def test_two_brands_with_the_same_traits_rarely_get_the_same_figure(self):
        def figures(name):
            return [cli.shape([cli.midi_number(n) for n in c["notes"]], c["lengths"])
                    for c in cli.candidates(brief_with(id=name))]

        shared = sum(any(x == y for x in figures(f"one-{i}") for y in figures(f"two-{i}")) for i in range(60))
        self.assertLessEqual(shared, 6)

    def test_variation_keeps_the_direction_of_the_named_contour(self):
        for contour, templates in cli.CONTOURS.items():
            for template in templates:
                for steps in cli.variations(template):
                    self.assertEqual([b > a for a, b in zip(steps, steps[1:])],
                                     [b > a for a, b in zip(template, template[1:])], contour)
                    self.assertEqual(steps[-1], template[-1])

    def test_minor_mode_is_not_labelled_major(self):
        value = brief_with()
        value["traits"][0] = {"trait": "grounded", "avoid": "cold"}
        value["traits"][2]["avoid"] = "vague"
        item = cli.candidates(value)[0]
        self.assertEqual(item["mode"], "dorian")
        self.assertRegex(cli.cut_scores(value, item)["full"], r"@key \S+ minor\n")

    def test_distance_separates_and_detects_duplicates(self):
        a = cli.shape([60, 64, 67], [2, 2, 8])
        self.assertEqual(cli.distance(a, cli.shape([65, 69, 72], [4, 4, 16]))["total"], 0.0)
        self.assertGreater(cli.distance(a, cli.shape([72, 70, 63], [6, 2, 4]))["total"], 0.35)


class RenderedFolderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.temp.name) / "a"
        cls.manifest = cli.compose(copy.deepcopy(BRIEF), cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def copy_folder(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        target = Path(temp.name) / "copy"
        shutil.copytree(self.out, target)
        return target

    def test_same_brief_gives_the_same_bytes_and_another_seed_does_not(self):
        again = Path(self.temp.name) / "b"
        second = cli.compose(copy.deepcopy(BRIEF), again)
        self.assertEqual(second["signatures"], self.manifest["signatures"])
        for path in sorted(self.out.glob("*.wav")):
            self.assertEqual(cli.sha256(path), cli.sha256(again / path.name), path.name)
        other = cli.candidates(brief_with(seed=2))
        self.assertNotEqual([c["notes"] for c in other], [c["notes"] for c in self.manifest["signatures"]])

    def test_audio_is_audible_unclipped_and_within_limits(self):
        for item in self.manifest["signatures"]:
            for cut in cli.CUTS:
                metrics = synth.measure(self.out / f"{item['variant']}-{cut}.wav")
                self.assertEqual(synth.audio_issues(metrics, loop=cut == "bed"), [])
                self.assertLessEqual(metrics["peak_dbfs"], -1.0)
                self.assertEqual(metrics["sample_rate_hz"], 48000)
            self.assertLessEqual(item["measured"]["short"]["duration_seconds"], 1.5)
            self.assertLessEqual(item["measured"]["full"]["duration_seconds"], 5)

    def test_midi_program_follows_the_voice(self):
        programs = {"mallet": 12, "felt_piano": 0, "pluck": 24, "bell": 14, "soft_lead": 73}
        for item in self.manifest["signatures"]:
            data = (self.out / f"{item['variant']}-full.mid").read_bytes()
            self.assertIn(bytes([0x00, 0xC0, programs[item["voice"]]]), data)

    def test_silence_clipping_and_clicks_are_caught(self):
        folder = Path(self.temp.name)
        for name, value, expected in (("silent", 0, "silent"), ("clipped", 32767, "clipped"), ("click", 8000, "click")):
            path = folder / f"{name}.wav"
            synth.write_wav(path, array.array("h", [value]) * 9600, synth.RATE)
            self.assertTrue(any(expected in issue for issue in synth.audio_issues(synth.measure(path))), name)

    def test_high_band_share_tells_low_from_high(self):
        folder = Path(self.temp.name)
        low = synth.render([(0, 0.5, 40, 90, "soft_lead", 0.0)], 1.0, -3, folder / "low.wav")
        high = synth.render([(0, 0.5, 84, 90, "soft_lead", 0.0)], 1.0, -3, folder / "high.wav")
        self.assertLess(synth.measure(low)["share_of_energy_above_300hz"], 0.2)
        self.assertGreater(synth.measure(high)["share_of_energy_above_300hz"], 0.9)

    def test_distinct_passes_then_fails_on_a_duplicated_score(self):
        self.assertTrue(cli.distinct(self.out)["passed"])
        folder = self.copy_folder()
        shutil.copy(folder / "A-full.score.txt", folder / "B-full.score.txt")
        result = cli.distinct(folder)
        self.assertFalse(result["passed"])
        self.assertEqual(result["pairs"][0]["total"], 0.0)

    def test_edited_score_blocks_pack_until_rendered_and_holds_rights(self):
        folder = self.copy_folder()
        path = folder / "A-full.score.txt"
        path.write_bytes(path.read_bytes().replace(b"@tempo ", b"@tempo 1", 1))
        with self.assertRaisesRegex(ValueError, "changed since the last render"):
            pack(folder)
        ledger = cli.load_json(folder / "ledger.json")
        reasons = cli.rights(ledger, folder)["reasons"]
        self.assertTrue(any("changed since" in r["reason"] for r in reasons))

    def test_pack_leaves_every_listening_field_blank(self):
        folder = self.copy_folder()
        self.assertEqual(pack(folder)["verdict"], "HOLD")
        html = (folder / "listening-sheet.html").read_text(encoding="utf-8")
        self.assertNotIn(" checked", html)
        self.assertNotIn("autoplay", html)
        self.assertNotRegex(html, r'(src|href)="https?:')
        self.assertEqual(html.count("<audio "), 9)
        rubric = cli.load_json(folder / "rubric.json")
        for item in rubric["candidates"].values():
            self.assertEqual(set(item["listening"].values()), {None})
            self.assertEqual(item["decision"], "HOLD")

    def test_new_ledger_holds_until_every_item_is_signed(self):
        folder = self.copy_folder()
        ledger = cli.load_json(folder / "ledger.json")
        self.assertEqual(cli.rights(ledger, folder)["verdict"], "HOLD")

        def signed():
            return {"status": "confirmed", "by": "Test Owner", "date": "2026-12-22", "ref": "test fixture"}

        for key in ("creation", "composition", "master", "voice_consent", "samples", "disclosure"):
            ledger[key]["evidence"] = signed()
        ledger["composition"]["owner"] = ledger["master"]["owner"] = "Test Owner"
        ledger["contributors"][0].update(name="Test Owner", split="100%", confirmation=signed())

        internal = dict(ledger, intended_uses=["internal_review"])
        self.assertEqual(cli.rights(internal, folder)["verdict"], "INTERNAL_USE")

        ledger.update(territory="worldwide", release_approval=signed())
        result = cli.rights(ledger, folder)
        self.assertEqual((result["verdict"], result["reasons"]), ("RECORD_COMPLETE", []))
        self.assertTrue(any("does not decide" in n for n in result["notes"]))

        for label, change in (
            ("pending", lambda x: x["master"]["evidence"].update(status="pending")),
            ("unsigned", lambda x: x["master"]["evidence"].update(by="")),
            ("bad date", lambda x: x["master"]["evidence"].update(date="soon")),
            ("missing section", lambda x: x.pop("samples")),
            ("missing approval", lambda x: x.pop("release_approval")),
            ("samples not cleared", lambda x: x["samples"].update(used=True)),
            ("unknown use", lambda x: x.update(intended_uses=["anything"])),
            ("tampered hash", lambda x: x["asset"]["files"][0].update(sha256="0" * 64)),
            ("no files", lambda x: x["asset"].update(files=[])),
            ("path escape", lambda x: x["asset"]["files"][0].update(path="../a/brief.json")),
            ("missing file", lambda x: x["asset"]["files"][0].update(path="gone.wav")),
            ("no audio file", lambda x: x["asset"].update(
                files=[f for f in x["asset"]["files"] if f["path"].endswith(".txt")])),
            ("future signature", lambda x: x["master"]["evidence"].update(date="2999-01-01")),
            ("placeholder signer", lambda x: x["master"]["evidence"].update(by="TBD")),
            ("placeholder reference", lambda x: x["master"]["evidence"].update(ref="n/a")),
            ("owner not agreed", lambda x: x["master"].update(owner="not sure")),
            ("co-writer signed for by someone else", lambda x: x["contributors"].append(
                {"name": "Co Writer", "role": "writer", "split": "0%", "confirmation": signed()})),
            ("splits over 100", lambda x: x["contributors"].append(
                {"name": "Test Owner", "role": "writer", "split": "50%", "confirmation": signed()})),
            ("split not a number", lambda x: x["contributors"][0].update(split="most of it")),
            ("cloned voice, owner unnamed", lambda x: x["voice_consent"].update(required=True)),
            ("cloned voice, someone else signed", lambda x: x["voice_consent"].update(
                required=True, voice_owner="A Singer")),
            ("generator without its licence", lambda x: x["creation"].update(method="tool", plan="free")),
            ("samples with a bare signature", lambda x: x["samples"].update(used=True, clearance=signed())),
            *((f"empty {name}", lambda x, name=name: x.update({name: {}})) for name in (
                "asset", "creation", "composition", "master", "voice_consent", "samples", "disclosure")),
        ):
            with self.subTest(label):
                broken = copy.deepcopy(ledger)
                change(broken)
                self.assertEqual(cli.rights(broken, folder)["verdict"], "HOLD")

        licence = {**signed(), "licensor": "Test Library", "clause": "Licensee may use the loop in podcasts.",
                   "permits": list(BRIEF["heard"]), "expires": "never"}
        ledger["samples"].update(used=True, clearance=licence)
        self.assertEqual(cli.rights(ledger, folder)["verdict"], "RECORD_COMPLETE")
        for label, change in (
            ("expired", {"expires": "2020-01-01"}), ("no expiry stated", {"expires": ""}),
            ("use not covered", {"permits": ["podcast"]}), ("no clause", {"clause": ""}),
            ("no licensor", {"licensor": "unknown"}), ("unsigned", {"by": ""}),
        ):
            with self.subTest(licence=label):
                broken = copy.deepcopy(ledger)
                broken["samples"]["clearance"].update(change)
                self.assertEqual(cli.rights(broken, folder)["verdict"], "HOLD")

    def test_refresh_rehashes_and_voids_signatures_only_when_a_file_changed(self):
        folder = self.copy_folder()
        path = folder / "ledger.json"
        ledger = cli.load_json(path)
        for target in (ledger["master"]["evidence"], ledger["release_approval"]):
            target.update(status="confirmed", by="Test Owner", date="2026-12-22", ref="test fixture")
        cli.write_json(path, ledger)
        self.assertEqual(cli.refresh(path)["changed"], [])
        self.assertEqual(cli.load_json(path), ledger)
        with (folder / "A-full.wav").open("ab") as handle:
            handle.write(b"x")
        self.assertEqual(cli.refresh(path)["changed"], ["A-full.wav"])
        after = cli.load_json(path)
        self.assertEqual({after["master"]["evidence"]["status"], after["release_approval"]["status"]}, {"pending"})
        self.assertNotIn("files", {r["code"] for r in cli.rights(after, folder)["reasons"]})

    def test_record_starts_a_held_ledger_for_an_existing_file(self):
        folder = self.copy_folder()
        for method in ("tool", "licensed", "human"):
            path = cli.record(folder / "A-full.wav", method, ["social"])
            result = cli.rights(cli.load_json(path), folder)
            codes = {r["code"] for r in result["reasons"]}
            self.assertEqual(result["verdict"], "HOLD")
            self.assertEqual("licence" in codes, method != "human")
            self.assertNotIn("files", codes)
            with self.assertRaisesRegex(ValueError, "exists"):
                cli.record(folder / "A-full.wav", method, ["social"])
            path.unlink()

    def test_licensed_audio_clears_on_its_licence_without_the_library_composer_signing(self):
        folder = self.copy_folder()
        path = cli.record(folder / "A-full.wav", "licensed", ["social"])
        ledger = cli.load_json(path)
        signed = {"status": "confirmed", "by": "Test Buyer", "date": "2026-12-22", "ref": "invoice 1"}
        ledger["creation"].update(tool="Test Library", created_date="2026-12-01", evidence=signed)
        ledger["creation"]["licence"].update(signed, licensor="Test Library", clause="Use in social posts is allowed.",
                                             permits=["social"], expires="never")
        for key in ("composition", "master"):
            ledger[key].update(owner="Test Library", evidence=signed)
        ledger["voice_consent"].update(required=False, evidence=signed)
        ledger["samples"].update(used=False, evidence=signed)
        ledger.update(territory="worldwide", release_approval=signed)
        ledger["disclosure"].update(text="Library music", evidence=signed)
        self.assertEqual(cli.rights(ledger, folder)["reasons"], [])
        ledger["creation"]["licence"]["permits"] = ["podcast"]
        self.assertEqual(cli.rights(ledger, folder)["verdict"], "HOLD")

    def test_hand_edited_notes_reach_the_sheet(self):
        folder = self.copy_folder()
        path = folder / "A-full.score.txt"
        first = self.manifest["signatures"][0]["notes"][0]
        path.write_bytes(path.read_bytes().replace(f"P: {first}".encode(), b"P: C4", 1))
        cli.render_dir(cli.load_brief(folder / "brief.json"), folder)
        item = cli.load_json(folder / "signatures.json")["signatures"][0]
        self.assertEqual(item["notes"][0], "C4")
        pack(folder)
        html = (folder / "listening-sheet.html").read_text(encoding="utf-8")
        self.assertIn("Notes C4 ", html)
        self.assertIn("edited by hand", html)

    def test_sheet_escapes_names_and_says_references_were_not_used(self):
        folder = self.copy_folder()
        brief = cli.load_json(folder / "brief.json")
        brief.update(name="<script>alert(1)</script>", audience='"><img src=x onerror=alert(1)>')
        cli.write_json(folder / "brief.json", brief)
        manifest = cli.load_json(folder / "signatures.json")
        manifest["signatures"][0]["tempo"] = "<img src=x>"
        cli.write_json(folder / "signatures.json", manifest)
        pack(folder)
        html = (folder / "listening-sheet.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("<img", html)
        self.assertIn("did not use", html)


class SecondRoundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.temp.name) / "a"
        cls.manifest = cli.compose(copy.deepcopy(BRIEF), cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def copy_folder(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        target = Path(temp.name) / "copy"
        shutil.copytree(self.out, target)
        return target

    # 1. looping bed
    def test_bed_lasts_the_chosen_length_and_find_accepts_it(self):
        for item in self.manifest["signatures"]:
            pcm, rate = synth.read_wav(self.out / f"{item['variant']}-bed.wav")
            self.assertEqual(len(pcm) // 2, 30 * rate)
            track = {"id": item["variant"], "duration_seconds": item["measured"]["bed"]["duration_seconds"]}
            self.assertEqual(cli.rank(BRIEF, {"tracks": [track]})["results"][0]["reasons"]["duration"]["state"], "match")

    def test_two_copies_of_the_bed_join_without_a_click_or_level_jump(self):
        for variant in cli.VARIANTS:
            pcm, rate = synth.read_wav(self.out / f"{variant}-bed.wav")
            twice, seam = pcm + pcm, len(pcm)
            for channel in (0, 1):
                line = twice[channel::2]
                at = seam // 2
                near = max(abs(line[i + 1] - line[i]) for i in range(at - 480, at + 480) if i != at - 1)
                self.assertLessEqual(abs(line[at] - line[at - 1]), near * 1.2 + 2, variant)
                width = rate // 5
                before = math.sqrt(sum(v * v for v in line[at - width:at]) / width)
                after = math.sqrt(sum(v * v for v in line[at:at + width]) / width)
                self.assertGreater(before, 100, "the bed goes silent at the seam")
                self.assertLess(abs(20 * math.log10(after / before)), 1.5, variant)

    def test_seam_check_catches_a_file_that_does_not_loop(self):
        path = Path(self.temp.name) / "ramp.wav"
        synth.write_wav(path, array.array("h", [v for i in range(48000) for v in (i // 4, i // 4)]), synth.RATE)
        self.assertTrue(synth.audio_issues(synth.measure(path), loop=True))
        self.assertEqual(synth.audio_issues(synth.measure(self.out / "A-bed.wav"), loop=True), [])

    def test_bed_develops_and_its_length_is_bounded(self):
        _score, notes = cli.score_notes(self.out / "A-bed.score.txt")
        melody = [(round(start, 3), midi) for name, start, _length, midi, *_ in notes if name != "pad"]
        starts = [t for t, _ in melody]
        phrases, current = [], [melody[0][1]]
        for previous, (t, midi) in zip(starts, melody[1:]):
            if t - previous > 2.5:
                phrases.append(tuple(current))
                current = []
            current.append(midi)
        phrases.append(tuple(current))
        self.assertGreaterEqual(len(phrases), 3)
        self.assertGreaterEqual(len(set(phrases)), 3)
        for seconds, ok in ((10, True), (60, True), (9, False), (61, False), ("30", False)):
            limits = {**BRIEF["length_limits"], "bed_seconds": seconds}
            self.assertEqual(cli.brief_problems(brief_with(length_limits=limits)) == [], ok, seconds)

    def test_shortest_and_longest_beds_render(self):
        for seconds in (10, 60):
            folder = self.copy_folder()
            brief = brief_with(length_limits={**BRIEF["length_limits"], "bed_seconds": seconds})
            item = self.manifest["signatures"][1]
            cli.write_text(folder / "B-bed.score.txt", cli.cut_scores(brief, item)["bed"])
            metrics = cli.render_cut(brief, item, folder, "bed")
            self.assertEqual(metrics["duration_seconds"], seconds)

    # 2. verdict wording
    def test_no_file_calls_a_complete_record_release_ready(self):
        old = "RELEASE" + "_READY"
        files = [p for root in ("scripts", "docs", "skills", "examples", "tests") for p in (ROOT / root).rglob("*")
                 if p.is_file() and p.suffix in (".py", ".md", ".json", ".html")]
        self.assertEqual([str(p) for p in files if old in p.read_text(encoding="utf-8")], [])
        line = "not that it is true, and a person decides on release"
        self.assertIn(line, cli.COMPLETE_MEANS)
        for name in ("docs/SONIC-IDENTITY.md", "skills/sonic-identity/SKILL.md"):
            self.assertIn(line, (ROOT / name).read_text(encoding="utf-8"), name)

    # 3. edit one file
    def edit_full(self, folder, old, new):
        path = folder / "A-full.score.txt"
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        cli.write_text(path, text.replace(old, new, 1))

    def test_apply_derives_short_and_bed_from_an_edited_full_score(self):
        folder = self.copy_folder()
        line = next(l for l in (folder / "A-full.score.txt").read_text(encoding="utf-8").splitlines() if l.startswith("1 P:"))
        other = (folder / "B-full.score.txt").read_bytes()
        other_short = (folder / "B-short.score.txt").read_bytes()
        self.edit_full(folder, line, "1 P: C5q E5q G5e D5h")  # @time is now wrong; the command fixes it
        result = cli.apply(folder)
        self.assertEqual(result["changed"], ["A"])
        for cut, expected in (("short", [72, 76, 74]), ("bed", None)):
            _score, notes = cli.score_notes(folder / f"A-{cut}.score.txt")
            melody = [n[3] for n in notes if n[0] != "pad"]
            self.assertEqual(melody[:4] if expected is None else melody, expected or [72, 76, 79, 74])
        self.assertEqual((folder / "B-full.score.txt").read_bytes(), other)
        self.assertEqual((folder / "B-short.score.txt").read_bytes(), other_short)
        self.assertNotIn("files", {r["code"] for r in cli.rights(cli.load_json(folder / "ledger.json"), folder)["reasons"]})
        self.assertIn("Notes C5 E5 G5 D5", (folder / "listening-sheet.html").read_text(encoding="utf-8"))

    def test_apply_explains_what_is_wrong_in_plain_words_and_changes_nothing(self):
        line = next(l for l in (self.out / "A-full.score.txt").read_text(encoding="utf-8").splitlines() if l.startswith("1 P:"))
        for new, words in (
            ("1 P: C5q H5q G5h", "'H5q' is not a note"),
            ("1 P: C5q E5 G5h", "'E5' is not a note"),
            ("1 P: C5q E5h", "3 to 7 notes"),
            ("1 P: C5w E5w G5w", "too long"),
            ("1 P: C2q E2q G2h", "too low or too high"),
            ("1 P: [C5E5]q E5q G5h", "one note at a time"),
        ):
            with self.subTest(new):
                folder = self.copy_folder()
                self.edit_full(folder, line, new)
                before = {p.name: p.read_bytes() for p in folder.iterdir()}
                with self.assertRaisesRegex(ValueError, words):
                    cli.apply(folder)
                self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)
        folder = self.copy_folder()
        self.edit_full(folder, "[pluck]", "[kazoo]")
        with self.assertRaisesRegex(ValueError, "kazoo.*mallet"):
            cli.apply(folder)

    # 4. key signatures
    def test_every_key_gets_the_right_signature_in_midi_and_musicxml(self):
        for key, fifths, minor in (("C major", 0, 0), ("G# major", -4, 0), ("D# major", -3, 0), ("A# major", -2, 0),
                                   ("Db major", -5, 0), ("B major", 5, 0), ("C# minor", 4, 1), ("Ab minor", -7, 1),
                                   ("G# minor", 5, 1), ("F# major", 6, 0)):
            with self.subTest(key):
                self.assertEqual(scorelib.key_fifths(key), (fifths, "minor" if minor else "major"))
                score = scorelib.parse_score_text(f"@key {key}\n@time 4/4\n@motif a\n@thesis b\n[Piano]\n1 P: C4w\n")
                data = scorelib.write_midi(score, Path(self.temp.name) / "k.mid").read_bytes()
                self.assertIn(b"\xff\x59\x02" + bytes([fifths & 0xFF, minor]), data)

    # 5. one path and where to use it
    def test_pack_and_doc_cover_the_whole_path(self):
        folder = self.copy_folder()
        written = {Path(p).name for p in pack(folder)["written"]}
        doc = (ROOT / "docs" / "SONIC-IDENTITY.md").read_text(encoding="utf-8")
        skill = (ROOT / "skills" / "sonic-identity" / "SKILL.md").read_text(encoding="utf-8")
        for name in ("brief.json", "composition-direction.md", "listening-sheet.html", "rubric.json",
                     "cover-direction.md", "ledger.json", "release-checklist.md"):
            self.assertTrue(name == "brief.json" or name == "ledger.json" or name in written, name)
            self.assertIn(name, doc)
            self.assertIn(name, skill)
        direction = (folder / "composition-direction.md").read_text(encoding="utf-8")
        for heading in ("## Candidate A", "## Candidate C", "## Production steps"):
            self.assertIn(heading, direction)
        self.assertIn("## Where to use it", doc)
        self.assertGreaterEqual(doc.split("## Where to use it")[1].split("\n## ")[0].count("Not connected yet"), 3)


class LimitTests(unittest.TestCase):
    def brief(self, traits, avoid, short=1.5):
        return brief_with(
            traits=[{"trait": trait, "avoid": avoid} for trait in traits],
            instruments={"wanted": [], "ruled_out": []},
            length_limits={**BRIEF["length_limits"], "short_max_seconds": short},
        )

    def test_every_trait_mix_fits_every_short_limit(self):
        for traits in itertools.combinations(cli.CONFIG["traits"], 3):
            for avoid in cli.CONFIG["avoid"]:
                for short in (0.8, 1.0, 1.5):
                    brief = self.brief(traits, avoid, short)
                    self.assertEqual(cli.brief_problems(brief), [])
                    for variant in range(3):
                        item = cli.draft(brief, variant, 0)
                        head = cli.short_head(brief, item["lengths"], item["tempo"])
                        self.assertLessEqual(head * 2 * 15 / item["tempo"], short - 0.25, (traits, avoid, short))

    def test_the_shortest_cut_renders_at_the_limit_the_brief_sets(self):
        brief = brief_with(length_limits={**BRIEF["length_limits"], "short_max_seconds": 0.8})
        with tempfile.TemporaryDirectory() as temp:
            for item in cli.candidates(brief):
                cli.write_text(Path(temp) / f"{item['variant']}-short.score.txt", cli.cut_scores(brief, item)["short"])
                self.assertEqual(cli.render_cut(brief, item, Path(temp), "short")["duration_seconds"], 0.8)

    def test_a_tempo_no_short_cut_can_fit_is_refused_in_plain_words(self):
        brief = brief_with(length_limits={**BRIEF["length_limits"], "short_max_seconds": 0.8})
        with self.assertRaisesRegex(ValueError, "too slow for the short cut"):
            cli.short_head(brief, [4, 4, 8], 50)

    def test_find_never_asks_for_an_impossible_tempo(self):
        for traits in itertools.combinations(cli.CONFIG["traits"], 3):
            for avoid in cli.CONFIG["avoid"]:
                low, high = cli.wanted_profile(self.brief(traits, avoid))["tempo_bpm"]
                self.assertLessEqual(low, high, (traits, avoid))

    def test_find_matches_the_tempo_compose_picks_when_the_traits_are_outside_the_limits(self):
        brief = self.brief(("calm", "warm", "gentle"), "sleepy")
        self.assertEqual({item["tempo"] for item in cli.candidates(brief)}, {92})
        states = [cli.rank(brief, {"tracks": [{"id": "t", "tempo_bpm": bpm}]})["results"][0]["reasons"]["tempo"]["state"]
                  for bpm in (91, 92, 93)]
        self.assertEqual(states, ["miss", "match", "miss"])


class CatalogAndExampleTests(unittest.TestCase):
    def test_the_starter_brief_ships_with_the_profile_and_is_the_one_the_steps_name(self):
        name = "skills/sonic-identity/starter-brief.json"
        for text in ("skills/sonic-identity/SKILL.md", "docs/SONIC-IDENTITY.md"):
            self.assertIn(name, (ROOT / text).read_text(encoding="utf-8"))
        with stage_profile_payload(ROOT) as staged:
            brief = cli.load_brief(staged / name)
        self.assertEqual(brief["status"], "proposal")
        self.assertNotEqual(brief["id"], BRIEF["id"])

    def test_rank_shows_reasons_and_unknowns(self):
        catalog = {"tracks": [
            {"id": "fit", "tempo_bpm": 100, "key": "C major", "duration_seconds": "20", "lufs_integrated": -16,
             "vocals": False, "tags": ["Warm"]},
            {"id": "blank", "tempo_bpm": "", "key": ""},
        ]}
        first, second = cli.rank(BRIEF, catalog)["results"]
        self.assertEqual((first["id"], first["score"]), ("fit", 1.0))
        self.assertEqual(second["score"], 0.0)
        self.assertEqual({r["state"] for r in second["reasons"].values()}, {"unknown"})
        with self.assertRaises(ValueError):
            cli.rank(BRIEF, {"tracks": [{"title": "no id"}]})

    def test_oh_chama_is_on_hold_and_reports_the_packet_decision(self):
        folder = EXAMPLES / "oh-chama"
        result = cli.rights(cli.load_json(folder / "ledger.json"), folder)
        self.assertEqual(result["verdict"], "HOLD")
        codes = {r["code"] for r in result["reasons"]}
        self.assertTrue({"creation", "composition", "master", "samples", "release_approval"} <= codes)
        self.assertEqual(result["comparison"]["recorded"], "REVISE")

    def test_committed_starlight_files_match_their_recorded_hashes(self):
        """The WAV files are not committed; `render` must rebuild the recorded bytes."""
        source = EXAMPLES / "starlight"
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "starlight"
            shutil.copytree(source, folder, ignore=shutil.ignore_patterns("*.wav"))
            ledger = cli.load_json(folder / "ledger.json")
            for entry in ledger["asset"]["files"]:
                if not entry["path"].endswith(".wav"):
                    self.assertEqual(cli.sha256(folder / entry["path"]), entry["sha256"], entry["path"])
            before = cli.load_json(folder / "signatures.json")
            cli.render_dir(cli.load_brief(folder / "brief.json"), folder)
            self.assertEqual([s["measured"] for s in cli.load_json(folder / "signatures.json")["signatures"]],
                             [s["measured"] for s in before["signatures"]])
            result = cli.rights(ledger, folder)
            self.assertEqual(result["verdict"], "HOLD")
            if sys.platform == "linux":  # another platform's maths library may differ in the last bit
                self.assertNotIn("files", {r["code"] for r in result["reasons"]})

    def test_committed_examples_stay_small_and_hold_no_audio_files(self):
        files = [p for p in EXAMPLES.rglob("*") if p.is_file() and p.suffix != ".wav"]
        self.assertLess(sum(p.stat().st_size for p in files), 3_000_000)
        self.assertIn("examples/**/*.wav", (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_cli_exit_codes(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["validate", str(EXAMPLES / "starlight" / "brief.json")]), 0)
            self.assertEqual(cli.main(["rights", str(EXAMPLES / "oh-chama" / "ledger.json")]), 1)
            self.assertEqual(cli.main(["validate", "does-not-exist.json"]), 2)


if __name__ == "__main__":
    unittest.main()
