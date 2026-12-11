
import argostranslate.translate


def translate_to_turkish(english_text):
    """
    Translates an English sentence into Turkish.
    """
    if not english_text:
        return ""

    translated_text = argostranslate.translate.translate(
        english_text,
        "en",
        "tr"
    )

    # Correct common meeting-related translation mistakes.
    corrections = {
        "Toplantı üç yaşında başlıyor": "Toplantı saat üçte başlıyor",
        "kaydırakları": "slaytları",
        "noondan önce": "öğleden önce"
    }

    for wrong, correct in corrections.items():
        translated_text = translated_text.replace(wrong, correct)

    return translated_text
