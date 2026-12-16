import pytest
from pathlib import Path
from PyQt6.QtCore import Qt
import ScanCy

def test_uat_pelny_scenariusz_skanowania(qtbot):
    # 1. Uruchomienie głównego okna aplikacji (jak zrobienie tego przez użytkownika)
    okno = ScanCy.ScanCyMainWindow()  
    qtbot.addWidget(okno)
    okno.show()

    qtbot.mouseClick(okno.btn_start, Qt.MouseButton.LeftButton)

    def sprawdz_wynik_na_ekranie():
        assert "KK 22278" == okno.plate_widget.plate_text
        assert "Brak w bazie!" == okno.db_status_label.text()

    qtbot.waitUntil(sprawdz_wynik_na_ekranie, timeout=15000)
    qtbot.mouseClick(okno.btn_stop, Qt.MouseButton.LeftButton)
    qtbot.stop()