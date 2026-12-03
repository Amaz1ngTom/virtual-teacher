import unittest

from app.web_retrieval import OfficialWebRetriever, format_web_context


class _Response:
    url = "https://admission.jiangnan.edu.cn/zszy.htm"
    apparent_encoding = "utf-8"
    encoding = "utf-8"
    text = """<html><head><title>招生专业</title><style>hidden</style></head>
    <body><h1>招生专业</h1><script>ignore me</script>
    <section>食品学院 食品科学与工程 食品质量与安全</section></body></html>"""

    def raise_for_status(self):
        return None


class _Session:
    headers = {}

    def get(self, url, timeout):
        del url, timeout
        return _Response()


class OfficialWebRetrieverTests(unittest.TestCase):
    def test_reads_allowlisted_page_and_removes_script_text(self):
        retriever = OfficialWebRetriever()
        retriever.session = _Session()

        results = retriever.search(
            "jiangnan", "食品专业", ("admission.jiangnan.edu.cn",), top_k=1,
            seed_urls=("https://admission.jiangnan.edu.cn/zszy.htm",),
        )

        self.assertEqual(len(results), 1)
        self.assertIn("食品科学与工程", results[0]["text"])
        self.assertNotIn("ignore me", results[0]["text"])
        self.assertIn("联网网页", format_web_context(results))


if __name__ == "__main__":
    unittest.main()
