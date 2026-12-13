import unittest

from prguard import diffparse

DIFF = """diff --git a/pkg/mod.py b/pkg/mod.py
index 1111111..2222222 100644
--- a/pkg/mod.py
+++ b/pkg/mod.py
@@ -3,6 +3,8 @@ def helper():
 line three
 line four
-old line five
+new line five
+added line six
 line seven
 line eight
@@ -20,3 +22,4 @@
 tail a
 tail b
+tail c
"""

NEW_FILE = """diff --git a/pkg/new.py b/pkg/new.py
new file mode 100644
--- /dev/null
+++ b/pkg/new.py
@@ -0,0 +1,2 @@
+first
+second
"""


class DiffParseTests(unittest.TestCase):
    def test_added_and_removed_line_numbers(self):
        diff = diffparse.parse(DIFF)
        self.assertEqual(len(diff.files), 1)
        fd = diff.files[0]
        self.assertEqual(fd.path, "pkg/mod.py")
        self.assertEqual(fd.status, "modified")
        self.assertEqual(sorted(fd.added_lines), [5, 6, 24])
        self.assertEqual(fd.added_lines[5], "new line five")
        self.assertEqual(fd.removed_lines[5], "old line five")

    def test_hunk_ranges_cover_context(self):
        fd = diffparse.parse(DIFF).files[0]
        self.assertEqual(fd.hunk_ranges()[0], (3, 11))
        self.assertIn(7, fd.context_lines)

    def test_new_file_is_fully_added(self):
        fd = diffparse.parse(NEW_FILE).files[0]
        self.assertEqual(fd.status, "added")
        self.assertEqual(sorted(fd.added_lines), [1, 2])
        self.assertEqual(diffparse.parse(NEW_FILE).added_line_count, 2)

    def test_counts(self):
        diff = diffparse.parse(DIFF)
        self.assertEqual(diff.added_line_count, 3)
        self.assertEqual(diff.removed_line_count, 1)


if __name__ == "__main__":
    unittest.main()
