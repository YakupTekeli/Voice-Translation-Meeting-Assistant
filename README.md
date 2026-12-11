
## English-to-Turkish Translation

Recognized English transcript segments are translated into Turkish locally using [Argos Translate](https://github.com/argosopentech/argos-translate). The translation runs offline after the English-to-Turkish language package has been installed. No API key is required.

Each transcript segment contains:
- `segment_id`: Sequence number shared by the English and Turkish sentences.
- `english_text`: Recognized English sentence.
- `turkish_text`: Turkish translation of the sentence.

### Translation setup

Install the Python dependencies:

```sh
pip install -r requirements.txt
```

Download and install the English-to-Turkish language package once:

```sh
python -c "import argostranslate.package as p; packages=p.get_available_packages(); package=next(x for x in packages if x.from_code=='en' and x.to_code=='tr'); path=package.download(); p.install_from_path(path); print('English-Turkish package installed')"
```

Start the application:

```sh
python app.py
```

The frontend displays each English sentence alongside its Turkish translation.

### Acceptance tests

| English sentence | Expected Turkish translation |
|---|---|
| We did not approve the budget. | Bütçeyi onaylamadık. |
| The meeting starts at three. | Toplantı saat üçte başlıyor. |

The tests verify that negation and time expressions are translated correctly.
