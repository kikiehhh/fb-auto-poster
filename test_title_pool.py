#!/usr/bin/env python3
"""Title-shape rotation for long-form videos. No network, no secrets."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import title_pool
import yt_long

BASE = Path(__file__).resolve().parent


class ShapeTests(unittest.TestCase):
    def test_classify_known_shapes(self):
        self.assertEqual(title_pool.classify_shape("7 Misteri Alam yang Belum Terpecahkan"), "seven")
        self.assertEqual(title_pool.classify_shape("Kenapa laut dalam masih gelap bagi kita?"), "kenapa")
        self.assertEqual(title_pool.classify_shape("Bukan dongeng: tempat aneh yang memang ada"), "bukan")
        self.assertEqual(title_pool.classify_shape("Dari rumah Winchester sampai Pulau Boneka"), "dari")
        self.assertEqual(title_pool.classify_shape("Token Listrik Bunyi Terus, Ternyata Pak Karto Biangnya!"), "ternyata")
        self.assertEqual(title_pool.classify_shape("Lagu Anak Indonesia | Lagu Tidur Bayi | Kids Family"), "pipe")
        self.assertEqual(title_pool.classify_shape("Nyanyi Bareng Loki, Naila, dan Syssi: Lagu Tidur"), "nyanyi")

    def test_avoids_three_in_a_row(self):
        variants = [
            {"title": "7 Misteri Alam yang Belum Terpecahkan", "shape": "seven"},
            {"title": "Kenapa beberapa misteri alam masih belum terpecahkan?", "shape": "kenapa"},
            {"title": "Misteri alam yang sampai sekarang masih gelap", "shape": "plain"},
        ]
        recent = [
            "7 Pulau Paling Aneh di Dunia",
            "7 Fenomena Langit yang Bisa Kamu Saksikan",
        ]
        # Two sevens already; must not pick another seven.
        for seed in ("a", "b", "c", "d", "e", "topic:7-x"):
            chosen = title_pool.choose_variant(variants, recent, seed=seed)
            self.assertNotEqual(chosen["shape"], "seven", msg=chosen)

    def test_rosa_listicles_have_varied_shapes(self):
        data = json.loads((BASE / "listicles.json").read_text(encoding="utf-8"))
        for topic in data["topics"]:
            variants = topic.get("title_variants") or []
            self.assertGreaterEqual(len(variants), 3, msg=topic["id"])
            shapes = {title_pool.classify_shape(v["title"]) for v in variants}
            self.assertGreaterEqual(len(shapes), 2, msg=(topic["id"], shapes))
            for row in variants:
                title = row["title"]
                self.assertLessEqual(len(title), 100)
                self.assertTrue(title.strip())
                # Not the old 'Rahasia Dunia: ...' prefix, and not a Ternyata-every-time hook.
                self.assertFalse(title.lower().startswith("rahasia dunia:"))
            recent = ["7 Kota Kuno yang Hilang lalu Ditemukan Lagi", "7 Pulau Paling Aneh di Dunia"]
            picked = yt_long.build_title(dict(topic), recent=recent, seed=f"test:{topic['id']}")
            self.assertTrue(picked)
            self.assertLessEqual(len(picked), 100)
            self.assertNotEqual(title_pool.classify_shape(picked), "seven")

    def test_kids_shapes_rotate_off_pipe(self):
        recent = [
            "Lagu Anak Indonesia | Lagu Tidur Bayi, Bus Kecil | Kids Family",
            "Lagu Anak Indonesia | Lagu Belajar Angka, Mandi Busa | Kids Family",
        ]
        variants = [
            {"title": "Lagu Anak Indonesia | Lagu Tidur Bayi | Kids Family", "shape": "pipe"},
            {"title": "Nyanyi Bareng Loki, Naila, dan Syssi: Lagu Tidur Bayi", "shape": "nyanyi"},
            {"title": "Kumpulan Lagu Anak Ceria: Lagu Tidur Bayi", "shape": "kumpulan"},
        ]
        chosen = title_pool.choose_variant(variants, recent, seed="kids-id")
        self.assertNotEqual(chosen["shape"], "pipe")

    def test_drama_rewrite_breaks_ternyata_streak(self):
        recent = [
            "Token Listrik Bunyi Terus, Ternyata Pak Karto Biangnya!",
            "Kos Darmi Sepi, Ternyata Wifi-nya Dipakai Pak Gondo!",
        ]
        title = "Es Lilin Laris, Ternyata Resepnya dari Bu Darmi!"
        out = title_pool.diversify_drama_title(title, recent)
        self.assertNotEqual(title_pool.classify_shape(out), "ternyata")
        self.assertTrue(out.strip())
        self.assertLessEqual(len(out), 70)
        # A varied title is left alone.
        fresh = "Bayu Ketahuan Rekaman di Pos Ronda"
        self.assertEqual(title_pool.diversify_drama_title(fresh, recent), fresh)

    def test_layout_rotates(self):
        layouts = {title_pool.choose_layout(f"seed-{i}", n=4) for i in range(20)}
        self.assertGreaterEqual(len(layouts), 2)


if __name__ == "__main__":
    unittest.main()
