from app.data.cleaning import clean_fleet, clean_train, fix_text


def _raw(**overrides):
    base = {
        "id": "ld-1",
        "trainCode": "18014",
        "productName": "Media Distancia",
        "originName": "San SebastiÃ¡n/Donostia",
        "destinationName": "PrÃ­ncipe Pio",
        "nextStationName": "Madrid Puerta de Atocha",
        "nextStationCode": "60000",
        "latitude": 40.4,
        "longitude": -3.7,
        "delayMinutes": 22,
    }
    base.update(overrides)
    return base


def test_fix_text_repairs_mojibake_and_keeps_clean_text():
    assert fix_text("San SebastiÃ¡n/Donostia") == "San Sebastián/Donostia"
    assert fix_text("Atocha") == "Atocha"


def test_clean_train_rejects_coordinates_outside_spain():
    assert clean_train(_raw(latitude=0.0, longitude=0.0)) is None
    assert clean_train(_raw(id=None)) is None


def test_clean_train_clamps_negative_delay_and_fixes_names():
    cleaned = clean_train(_raw(delayMinutes=-4))
    assert cleaned["delay"] == 0
    assert cleaned["origin"] == "San Sebastián/Donostia"
    assert cleaned["destination"] == "Príncipe Pio"


def test_clean_fleet_drops_invalid_records():
    payload = {"trains": [_raw(), _raw(id="ld-2", latitude=None)]}
    assert [t["id"] for t in clean_fleet(payload)] == ["ld-1"]
