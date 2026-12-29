"""Regression test suite for JVH Human AI profile memory, attribution, and echo guards."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from memory import SessionMemory
from policy import needs_retry_reason


class TestProfileMemory(unittest.TestCase):
    def test_01_prefer_coffee_does_not_overwrite_language(self) -> None:
        m = SessionMemory(user_id="t1")
        m.ingest_user_message("My favorite programming language is Python.")
        m.ingest_user_message("I prefer coffee.")
        self.assertEqual(m.get_fact("favorite_language"), "Python")

    def test_02_hinglish_chai_does_not_become_language(self) -> None:
        m = SessionMemory(user_id="t2")
        m.ingest_user_message("Mujhe chai pasand hai.")
        self.assertIsNone(m.get_fact("favorite_language"))

    def test_03_what_do_you_know_about_me_returns_facts(self) -> None:
        m = SessionMemory(user_id="t3")
        m.ingest_user_message("My name is Ananya. I study at NIT Trichy. My favorite programming language is Rust.")
        ans = m.answer_memory_query("What do you know about me?")
        self.assertIsNotNone(ans)
        self.assertIn("Ananya", ans)
        self.assertIn("NIT Trichy", ans)
        self.assertIn("Rust", ans)

    def test_04_startup_name_does_not_return_personal_name(self) -> None:
        m = SessionMemory(user_id="t4")
        m.ingest_user_message("My name is Vijay. I am building a startup called JVH Human AI.")
        ans = m.answer_memory_query("What is my startup name?")
        self.assertIsNotNone(ans)
        self.assertIn("JVH Human AI", ans)
        self.assertNotIn("name: Vijay", ans)

    def test_05_cpp_csharp_go_rust_preserved(self) -> None:
        for lang in ("C++", "C#", "Go", "Rust"):
            with self.subTest(lang=lang):
                m = SessionMemory(user_id=f"t5_{lang}")
                m.ingest_user_message(f"My favorite programming language is {lang}.")
                self.assertEqual(m.get_fact("favorite_language"), lang)

    def test_06_correction_supersedes_old_value(self) -> None:
        m = SessionMemory(user_id="t6")
        m.ingest_user_message("My favorite programming language is Python.")
        m.ingest_user_message("Actually, I prefer Go now.")
        self.assertEqual(m.get_fact("favorite_language"), "Go")
        self.assertEqual(m.corrections["favorite_language"]["old"], "Python")

    def test_07_assistant_suggestion_never_stored(self) -> None:
        m = SessionMemory(user_id="t7")
        m.record_message("assistant", "Would you like help processing your grief? You seem to like English.")
        self.assertFalse(m.set_preference("interest", "English", source_role="assistant"))
        ans = m.answer_memory_query("What have I told you about myself?")
        self.assertIsNotNone(ans)
        self.assertNotIn("grief", ans.lower())
        self.assertNotIn("english", ans.lower())

    def test_08_forget_all_clears_everything(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            m = SessionMemory(user_id="t8", persistent_enabled=True, storage_dir=Path(tmp))
            m.ingest_user_message("My name is Kabir. I live in Jaipur.")
            m.forget_all()
            self.assertEqual(m.preferences, {})
            self.assertEqual(m.message_log, [])
            self.assertFalse(m._file_path().exists())

    def test_09_single_field_forget_filters_history(self) -> None:
        m = SessionMemory(user_id="t9")
        m.ingest_user_message("My live in Delhi. I live in Delhi. My favorite programming language is Go.")
        hist = [
            {"role": "user", "content": "I live in Delhi."},
            {"role": "user", "content": "My favorite programming language is Go."},
        ]
        m.forget("city")
        filtered = m.filter_history_for_forgotten(hist)
        self.assertIsNone(m.get_fact("city"))
        self.assertEqual(len(filtered), 1)
        self.assertIn("Go", filtered[0]["content"])

    def test_10_persistent_session_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            m1 = SessionMemory(user_id="ui_aaa111", persistent_enabled=True, storage_dir=Path(tmp))
            m2 = SessionMemory(user_id="ui_bbb222", persistent_enabled=True, storage_dir=Path(tmp))
            m1.ingest_user_message("My name is Rohan.")
            m2.ingest_user_message("My name is Meera.")
            m1_reload = SessionMemory(user_id="ui_aaa111", persistent_enabled=True, storage_dir=Path(tmp))
            m1_reload.load_persistent()
            self.assertEqual(m1_reload.get_fact("name"), "Rohan")
            self.assertEqual(m2.get_fact("name"), "Meera")

    def test_11_third_party_and_negation_excluded(self) -> None:
        m = SessionMemory(user_id="t11")
        m.ingest_user_message("My friend Rahul studies at IIT Delhi. I do not study at IIT Bombay. I study at IIIT Kota.")
        self.assertEqual(m.get_fact("institution"), "IIIT Kota")

    def test_12_echo_guard_catches_hinglish_but_skips_grammar(self) -> None:
        u_hng = "Yaar mere saare friends internship le chuke hain, bas meri nahi lagi."
        r_echo = "Mere saare friends internship le chuke hain, bas meri nahi lagi."
        self.assertIsNotNone(needs_retry_reason(u_hng, r_echo))

        u_gram = "Correct my grammar: He don't wants to go there."
        r_gram = "He don't wants to go there."
        self.assertIsNone(needs_retry_reason(u_gram, r_gram))

    def test_13_speaker_correction_guard_fires(self) -> None:
        u_corr = "Actually, I was talking about my younger brother."
        r_bad = "I'm sorry you failed. Take it step by step."
        self.assertIsNotNone(needs_retry_reason(u_corr, r_bad))
        self.assertIsNone(needs_retry_reason(u_corr, "I'm sorry your brother is going through this."))


if __name__ == "__main__":
    unittest.main()
