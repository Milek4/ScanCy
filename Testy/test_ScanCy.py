import sys
import ScanCy
from PyQt6.QtGui import QColor, QPixmap
from PyQt6.QtWidgets import QApplication
from pathlib import Path
import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock


app = QApplication.instance() or QApplication([])

#Tablica zdjęć testowych    
PRZYPADKI_ZDJEC = [
    (Path(r"C:\Users\lenovo\Desktop\ScanCy_testy\Tablica2_test.jpg"), "WN 8633M","BRAK"),
    (Path(r"C:\Users\lenovo\Desktop\ScanCy_testy\Tablica_test.jpg"), "KK 22278","BRAK"),
    (Path(r"C:\Users\lenovo\Desktop\ScanCy_testy\Tablica3_test.jpg"), "HPU D279","BRAK"),
    (Path(r"C:\Users\lenovo\Desktop\ScanCy_testy\TablicaPol_test.jpg"), "KR 4W268","POLICJA"),
    (Path(r"C:\Users\lenovo\Desktop\ScanCy_testy\TablicaSkra_test.jpg"), "BZA 44H7","SKRADZIONY"),
    (Path(r"C:\Users\lenovo\Desktop\ScanCy_testy\TablicaPol2_test.jpg"), "KK 2408U","POLICJA"),
]

OCZEKIWANE_PRAWDOPODOBIENSTWO = {
    "POLICJA": 100,
    "SKRADZIONY": 1,
    "BRAK": 15,
}

def _utworz_fake_self():
    return SimpleNamespace(
        _last_ui_signature=None,
        prob_label=MagicMock(),
        plate_widget=MagicMock(),
        tri_icon=MagicMock(),
        police_text=MagicMock(),
        alert_box=MagicMock(),
        db_status_label=MagicMock(),
        lbl_marka=MagicMock(),
        lbl_model=MagicMock(),  
        lbl_rok=MagicMock(),
        lbl_kolor=MagicMock(),
    )

    
@pytest.mark.parametrize("img_path,oczekiwana_tablica,typ", PRZYPADKI_ZDJEC)
def test_prawdziwy_ocr_na_zdjeciu(img_path,oczekiwana_tablica,typ):
    _ = app
 
    assert img_path.exists(), f"Brak pliku testowego: {img_path}"

    pm = QPixmap(str(img_path))
    assert not pm.isNull()

    worker = ScanCy.PlateReaderWorker(pm)
    odczytane = []
    worker.plate_read.connect(lambda plate, prob: odczytane.append((plate, prob)))

    worker.run()

    
    assert len(odczytane) >= 1
    plate, prob = odczytane[0]
    assert plate == oczekiwana_tablica
    assert len(plate.replace(" ", "")) >= 6
    assert 1 <= prob <= 99
    
@pytest.mark.parametrize("img_path,oczekiwana_tablica,typ", PRZYPADKI_ZDJEC)
def test_poprawny_skan_klasy(img_path,oczekiwana_tablica,typ):
    
    fake_self = _utworz_fake_self()
    in_database = typ 
    probability = {
        "POLICJA": 100,
        "SKRADZIONY": 1,
    }.get(typ, 15)
    
    ScanCy.ScanCyMainWindow.update_analysis(
        fake_self,
        probability=probability,
        plate=oczekiwana_tablica,
        in_database=in_database,
        db_category=typ,
    )

    fake_self.prob_label.setText.assert_any_call(
        f"PRAWDOPODOBIEŃSTWO: {probability}%"
    )

    if typ == "SKRADZIONY":
        fake_self.db_status_label.setText.assert_called_once_with("SKRADZIONY POJAZD!!!")
        fake_self.prob_label.setStyleSheet.assert_called()
        fake_self.db_status_label.setStyleSheet.assert_called_once()
    else:
        fake_self.police_text.setText.assert_called_once_with("POTENCJALNA POLICJA")
        fake_self.tri_icon.setStyleSheet.assert_called()
        fake_self.alert_box.setStyleSheet.assert_called_once()

        oczekiwany_komunikat = {
            "POLICJA": "W BAZIE POLICJI!!!",
            "SPRAWDZANIE": "Sprawdzanie w bazie...",
            "BLAD": "Błąd połączenia z bazą",
        }.get(typ, "Brak w bazie!")

        fake_self.db_status_label.setText.assert_called_once_with(oczekiwany_komunikat)
        fake_self.db_status_label.setStyleSheet.assert_called_once()