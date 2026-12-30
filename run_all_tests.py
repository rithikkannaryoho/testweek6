import datetime
import sys
import unittest


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for s in self.streams:
            s.write(text)

    def flush(self):
        for s in self.streams:
            s.flush()


suite = unittest.defaultTestLoader.discover(".", pattern="test_task*.py")
with open("test_report.md", "w", encoding="utf-8") as f:
    f.write(f"# Test report\n\nRun on {datetime.datetime.now():%Y-%m-%d %H:%M}\n\n```\n")
    result = unittest.TextTestRunner(stream=Tee(sys.stdout, f), verbosity=2).run(suite)
    f.write("```\n\n")
    verdict = "ALL TESTS PASSED" if result.wasSuccessful() else "SOME TESTS FAILED"
    f.write(f"**{verdict}**: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors.\n")
print(f"\nReport saved to test_report.md: {verdict}")
sys.exit(0 if result.wasSuccessful() else 1)