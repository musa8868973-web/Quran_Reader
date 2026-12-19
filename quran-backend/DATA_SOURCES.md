# Data sources, integrity and licenses

**No Quran text in this project was typed, generated or edited by hand or by AI.** Every ayah, translation and
number is imported by `scripts/build_db.py` from the sources below and then validated.

## Where the data comes from

All files are fetched from the open dataset repository **fawazahmed0/quran-api** (code: Unlicense), which collects
editions from their original publishers. The exact edition files are listed in `data/sources.json`.

| Key | Content | Original source (per the dataset's metadata) |
|---|---|---|
| `uthmani` | Arabic, Uthmani script (Madinah Mushaf, Hafs) | King Fahd Quran Printing Complex, qurancomplex.gov.sa |
| `indopak` | Arabic, Indo-Pak script | King Fahd Quran Printing Complex, fonts.qurancomplex.gov.sa |
| `ur-jalandhry` | Urdu translation, Fateh Muhammad Jalandhry | tanzil.net |
| `ur-maududi` | Urdu translation, Abul A'la Maududi | tanzil.net |
| `ur-junagarhi` | Urdu translation, Muhammad Junagarhi | tanzil.net |
| `ur-ahmedali` | Urdu translation, Ahmed Ali | tanzil.net |
| `en-sahih` | English, Saheeh International | tanzil.net |
| `en-yusufali` | English, Abdullah Yusuf Ali | tanzil.net |
| `tl-latin` | English transliteration | tanzil.net |

Structure data (juz, page, ruku, manzil, hizb quarter, sajdah ayahs, surah names, revelation place) comes from
the same repository's `info.json`. The revelation place (meccan/medinan) is that dataset's classification; scholars
differ on a few surahs.

## How integrity is protected

1. **Checksums:** `data/manifest.json` stores the SHA-256 of every source file. If a file changes, the build stops
   until you review it and run `python scripts/build_db.py --update-manifest`.
2. **Structure validation:** 114 surahs, 6,236 ayahs, identical numbering and order in every edition, no empty ayah,
   30 juz, 604 pages, 556 rukus, 7 manzils, 15 sajdah ayahs, section numbers never go backwards.
3. **Cross-check:** the Uthmani and Indo-Pak scripts come from separate files; after normalisation they must agree
   (currently 99.79% of ayahs match exactly, the rest differ only in spacing conventions).
4. **Tests:** `pytest` checks all of the above on the built database (`tests/test_data_integrity.py`).

These checks prove the data is **complete, consistent and unmodified from its source**. They cannot prove that the
source itself is free of errors. Before you launch, have a qualified person proof-read a sample of the Arabic and
the Urdu text against a printed mushaf.

## Licenses: please read before you put ads on the site

I could not verify the license terms of each edition from my environment, and they are **not all the same**.
Translations and Quran text are usually free to share only under conditions (credit, no changes, sometimes
non-commercial). Before you use this commercially or with ads, check:

- Tanzil terms: https://tanzil.net/docs/ (text) and the page of each translation at https://tanzil.net/trans/
- King Fahd Complex terms: https://qurancomplex.gov.sa/
- Audio providers (EveryAyah, Islamic Network): their own terms of use

If a source does not allow your use, remove its entry from `data/sources.json` and rebuild, or contact the publisher.

## Suggested credit line for your site footer

> Arabic text: King Fahd Quran Printing Complex. Translations: Fateh Muhammad Jalandhry, Abul A'la Maududi,
> Muhammad Junagarhi, Ahmed Ali, Saheeh International, Abdullah Yusuf Ali. Data via Tanzil Project and
> fawazahmed0/quran-api.

The API returns a `sources` object with the translator and origin of every text it sends, so the frontend can show
credit next to each translation automatically.

## Rebuilding or adding a translation

```bash
# add an entry to data/sources.json (file name = edition name from the repository's editions.json)
python scripts/build_db.py --update-manifest
pytest
```
Use `--offline` to rebuild only from the cached files in `data/raw/`.
