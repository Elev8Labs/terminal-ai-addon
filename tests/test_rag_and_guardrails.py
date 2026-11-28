import unittest
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import guardrails
from rag_engine import LocalVectorDB, RAGRetriever, cosine_similarity
import rag_scraper


class TestGuardrails(unittest.TestCase):
    def test_coding_queries_allowed(self):
        valid_queries = [
            "how do I fix ModuleNotFoundError: No module named 'cgi' in Python?",
            "explain python 3.12 type parameter syntax",
            "what does $ ls -la do in bash?",
            "how to debug docker container exited with status 1",
            "how to use asyncio.gather in python 3.11+",
        ]
        for q in valid_queries:
            allowed, refusal = guardrails.validate_input(q)
            self.assertTrue(allowed, f"Expected '{q}' to be allowed")
            self.assertEqual(refusal, "")

    def test_offtopic_queries_blocked(self):
        blocked_queries = [
            "write a romantic poem about roses",
            "tell me a funny story about dragons",
            "who should I vote for in the election?",
            "do you love me?",
            "tell me a joke about animals",
        ]
        for q in blocked_queries:
            allowed, refusal = guardrails.validate_input(q)
            self.assertFalse(allowed, f"Expected '{q}' to be blocked")
            self.assertEqual(refusal, guardrails.REFUSAL_MESSAGE)

    def test_guardrail_prompt_formatting(self):
        prompt = guardrails.format_guardrail_prompt("Base prompt")
        self.assertIn("STRICT GUARDRAILS & ROLE DIRECTIVES", prompt)
        self.assertIn(guardrails.REFUSAL_MESSAGE, prompt)

    def test_courtesy_greetings(self):
        greetings = ["hi", "hello", "hey", "thanks", "thank you", "who are you?"]
        for g in greetings:
            reply = guardrails.check_courtesy(g)
            self.assertTrue(bool(reply), f"Expected courtesy response for '{g}'")


class TestRAGEngine(unittest.TestCase):
    def setUp(self):
        self.test_db_path = os.path.join(os.path.dirname(__file__), "test_rag.db")
        if os.path.exists(self.test_db_path):
            try:
                os.remove(self.test_db_path)
            except OSError:
                pass
        self.db = LocalVectorDB(self.test_db_path)

    def tearDown(self):
        del self.db
        if os.path.exists(self.test_db_path):
            try:
                os.remove(self.test_db_path)
            except OSError:
                pass

    def test_cosine_similarity(self):
        v1 = [1.0, 0.0, 0.0]
        v2 = [1.0, 0.0, 0.0]
        v3 = [0.0, 1.0, 0.0]
        self.assertAlmostEqual(cosine_similarity(v1, v2), 1.0)
        self.assertAlmostEqual(cosine_similarity(v1, v3), 0.0)

    def test_ingestion_and_retrieval(self):
        count = rag_scraper.run_ingestion(self.test_db_path)
        self.assertGreater(count, 0)
        self.assertEqual(self.db.count(), count)

        retriever = RAGRetriever(db=self.db)
        self.assertTrue(retriever.is_python_relevant("python 3.12 generic type parameters"))
        self.assertFalse(retriever.is_python_relevant("git checkout main"))

        context = retriever.retrieve_context("how do I declare generic type parameters in Python 3.12?")
        self.assertIn("PEP 695", context)


class TestModelMatching(unittest.TestCase):
    def test_match_model_variations(self):
        from ai_assistant import match_model

        available = ["qwen3:8b", "llama3.2:3b", "codellama:7b"]

        # Exact match
        self.assertEqual(match_model("qwen3:8b", available), "qwen3:8b")

        # Hyphen vs colon normalization
        self.assertEqual(match_model("qwen3-8b", available), "qwen3:8b")

        # Base name match
        self.assertEqual(match_model("qwen3", available), "qwen3:8b")
        self.assertEqual(match_model("llama3.2", available), "llama3.2:3b")

        # Fallback to available model when requested is missing
        self.assertEqual(match_model("qwen2.5-coder:14b", available), "qwen3:8b")
        self.assertEqual(match_model("nonexistent-model", available), "qwen3:8b")


if __name__ == "__main__":
    unittest.main()
