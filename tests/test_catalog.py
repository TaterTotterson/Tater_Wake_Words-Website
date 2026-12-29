import unittest

from scripts.build_wiki import normalize_catalog, normalize_requests, phrase_key


RAW = "https://raw.githubusercontent.com/TaterTotterson/Tater-Wake-Words/main/"


def package(generation, name, *, language="en", bundle=True, esphome=True):
    slug = phrase_key(name).replace(" ", "_")
    source = f"microWakeWordsV{generation}"
    prefix = f"{RAW}{source}/{slug}"
    data = {
        "label": name,
        "slug": slug,
        "source": source,
        "trained_languages": [language],
        "version": 2,
    }
    if bundle:
        data["bundle_url"] = prefix + ".wake-bundle.json"
    if esphome:
        data["esphome_url"] = prefix + ".esphome.json"
    return data


class CatalogTests(unittest.TestCase):
    def test_matching_phrases_use_one_row_and_keep_all_versions(self):
        v9 = package(9, "Hey Tater")
        snapshot = normalize_catalog({"entries": [
            package(8, "Hey_Tater"),
            package(10, "HEY TATER"),
            v9, v9,
            package(9, "Hola Tater", language="es"),
        ]})
        self.assertEqual([record["id"] for record in snapshot["words"]], ["hey tater", "hola tater"])
        self.assertEqual([v["generation"] for v in snapshot["words"][0]["versions"]], [10, 9, 8])
        self.assertIn("microWakeWordsV8", snapshot["words"][0]["versions"][2]["links"]["esphome"])

    def test_formats_are_specific_to_each_version(self):
        legacy = package(3, "Okay Potato", bundle=False, esphome=False)
        legacy["url"] = RAW + "microWakeWordsV3/okay_potato.json"
        legacy["model_url"] = RAW + "microWakeWordsV3/okay_potato.tflite"
        modern = package(10, "Okay Potato", esphome=False)
        snapshot = normalize_catalog({"entries": [legacy, modern]})
        packages = snapshot["words"][0]["versions"]
        self.assertEqual(list(packages[0]["links"]), ["bundle"])
        self.assertEqual(list(packages[1]["links"]), ["esphome"])

    def test_invalid_links_do_not_become_install_options(self):
        valid = package(10, "Hey Tater", esphome=False)
        invalid = package(11, "Fake", esphome=False)
        invalid["bundle_url"] = "https://example.org/fake.wake-bundle.json"
        snapshot = normalize_catalog({"entries": [valid, invalid]})
        self.assertEqual([word["id"] for word in snapshot["words"]], ["hey tater"])

    def test_quality_report_belongs_to_the_selected_bundle_version(self):
        current = package(11, "Annett")
        current["quality_url"] = current["bundle_url"].replace(".wake-bundle.json", ".quality.json")
        current["wake_verifier_available"] = True
        older = package(10, "Annett")
        older["quality_url"] = current["quality_url"]
        legacy = package(9, "Annett", bundle=False)
        legacy["quality_url"] = "https://example.org/annett.quality.json"
        versions = normalize_catalog({"entries": [current, older, legacy]})["words"][0]["versions"]
        self.assertEqual(versions[0]["qualityUrl"], current["quality_url"])
        self.assertNotIn("qualityUrl", versions[1])
        self.assertNotIn("qualityUrl", versions[2])
        self.assertEqual(list(versions[0]["links"]), ["bundle", "esphome"])
        self.assertIn("On-device wake verifier", versions[0]["engines"])

    def test_phrase_key_handles_case_separators_and_apostrophes(self):
        self.assertEqual(phrase_key("  Hey__TATER! "), "hey tater")
        self.assertEqual(phrase_key("What’s up"), "whats up")
        self.assertNotEqual(phrase_key("Café"), phrase_key("Cafe"))

    def test_public_issue_status_and_catalog_link(self):
        catalog = normalize_catalog({"entries": [package(10, "Hey Tater")]})

        def issue(number, title, labels=(), state="open", **extra):
            return {"number": number, "title": title, "state": state,
                    "labels": [{"name": value} for value in labels], **extra}

        snapshot = normalize_requests([
            issue(1, "mww: mww: Hey Tater", ("mww-added",), "closed", user={"login": "ignored"}),
            issue(2, "mww: potato", ("mww-processing",)),
            issue(3, "mww: turnip"),
            issue(4, "mww: carrot", ("mww-failed",)),
            issue(5, "mww: radish", state="closed"),
            issue(6, "mww: PR", pull_request={}),
            issue(7, "Unrelated issue"),
        ], catalog)
        records = snapshot["requests"]
        self.assertEqual([r["status"] for r in records], ["available", "progress", "queued", "attention", "closed"])
        self.assertEqual(records[0]["wordId"], "hey tater")
        self.assertNotIn("user", records[0])
        self.assertIsNone(records[1]["wordId"])
