import glob, json, os, shutil, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import ytgrab as y


class Captions(unittest.TestCase):
    def write(self, text):
        f = tempfile.NamedTemporaryFile("w", delete=False); f.write(text); f.close()
        self.addCleanup(os.remove, f.name); return f.name

    def test_json3_skips_empty_events(self):
        p = self.write(json.dumps({"events": [{"tStartMs": 1500, "segs": [{"utf8": "hello "}, {"utf8": "there"}]},
                                              {"tStartMs": 2000}, {"tStartMs": 3000, "segs": [{"utf8": "\n"}]}]}))
        self.assertEqual(y.parse_json3(p), [(1.5, "hello there")])

    def test_vtt_drops_rolling_repeats_and_tags(self):
        p = self.write("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n<c>one</c>\n\n00:01:05.000 --> 00:01:06.000\none\ntwo\n")
        self.assertEqual(y.parse_vtt(p), [(1, "one"), (65, "two")])

    def test_group_breaks_at_a_sentence_end_and_keeps_every_word(self):
        lines = [(0, "a"), (20, "b"), (31, "c."), (40, "d")]
        self.assertEqual(y.group(lines), [(0, "a b c."), (40, "d")])

    def test_group_does_not_wait_forever_for_a_full_stop(self):
        self.assertEqual(len(y.group([(t, "x") for t in range(0, 200, 10)])), 3)

    def test_times(self):
        self.assertEqual((y.ts(65), y.ts(3725)), ("01:05", "1:02:05"))


@unittest.skipUnless(shutil.which("ffmpeg", path=y.ENV["PATH"]), "needs ffmpeg")
class Frames(unittest.TestCase):
    def test_frames_and_sheets(self):
        with tempfile.TemporaryDirectory() as d:
            v = os.path.join(d, "v.mp4")
            y.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=1280x720:r=5:d=20", v])
            y.sample_frames(v, os.path.join(d, "f"), 20, 5)
            y.contact_sheets(os.path.join(d, "f"), os.path.join(d, "s"))
            self.assertEqual([os.path.basename(f) for f in sorted(glob.glob(d + "/f/*"))],
                             ["00002_00-02.jpg", "00006_00-06.jpg", "00010_00-10.jpg", "00014_00-14.jpg", "00018_00-18.jpg"])
            s = sorted(os.path.basename(f) for f in glob.glob(d + "/s/*"))
            self.assertEqual(s, ["sheet00__00-02_00-06_00-10_00-14.jpg", "sheet01__00-18.jpg"])


if __name__ == "__main__":
    unittest.main()
