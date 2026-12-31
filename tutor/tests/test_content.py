import json
import unittest

from tutor.content import BadAnswer, clean_course, clean_sections, read_json


class ContentTests(unittest.TestCase):
    """What the AI sends is never trusted. Runs without a database."""

    def test_reads_json_also_from_a_code_block(self):
        self.assertEqual(read_json('{"a": 1}'), {"a": 1})
        self.assertEqual(read_json('```json\n{"a": 1}\n```'), {"a": 1})
        for text in ("", "Hello", "[1]", '{"a": '):
            with self.subTest(text=text), self.assertRaises(BadAnswer):
                read_json(text)

    def test_course_is_limited_and_without_doubles(self):
        topics = [{"title": f" Topic  {n} ", "minutes": 9999} for n in range(100)]
        data = {"title": "X" * 300, "topics": [{"title": "topic 0"}, "bad", {}, *topics]}
        course = clean_course(data)
        self.assertEqual(len(course["title"]), 100)
        self.assertLessEqual(len(course["topics"]), 40)
        titles = [item["title"].casefold() for item in course["topics"]]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertEqual(course["topics"][0]["minutes"], 45)
        self.assertEqual(course["topics"][1]["minutes"], 240)
        self.assertFalse(course["is_exam"])

    def test_refused_and_empty_courses(self):
        self.assertIsNone(clean_course({"can_teach": False}))
        for data in ({}, {"title": "X", "topics": []}, {"title": "X", "topics": "a"}):
            with self.subTest(data=data), self.assertRaises(BadAnswer):
                clean_course(data)

    def test_sections(self):
        sections = clean_sections(
            {"sections": [{"kind": "evil", "body": "Hi"}, {"title": "empty"}, {"body": 5}]}
        )
        self.assertEqual(sections, [{"kind": "text", "title": "", "body": "Hi", "code": ""}])
        json.dumps(sections)
        with self.assertRaises(BadAnswer):
            clean_sections({"sections": [{"title": "only a title"}]})
