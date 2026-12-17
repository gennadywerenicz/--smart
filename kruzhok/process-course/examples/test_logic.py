"""Тесты логики без железа: гоняются локально и в CI."""
import json
import os
import time

import pytest

from check_ai_answer import check_ai_answer
from check_bom import check_bom
from check_delivery import check_delivery, sha256
from check_docs import stale_docs
from clean_secrets import clean_secrets
from log_action import log_action
from searx_filter import SecretInQuery, check_query


# --- clean_secrets ---
def test_clean_password_and_key():
    out = clean_secrets('password="qwerty" api_key="sk-1234567890abcdefghij"')
    assert "qwerty" not in out
    assert "sk-1234567890" not in out
    assert "***" in out


def test_clean_define_and_bearer():
    out = clean_secrets("#define WIFI_PASSWORD hunter2\nAuthorization: Bearer abc.def.ghi")
    assert "hunter2" not in out
    assert "abc.def.ghi" not in out


def test_clean_url_credentials_and_ip_default_kept():
    out = clean_secrets("https://user:pass123@host.local/x ip=192.168.1.10")
    assert "pass123" not in out
    assert "192.168.1.10" in out  # IP по умолчанию не секрет
    assert "192.168.1.10" not in clean_secrets("192.168.1.10", mask_ip=True)


def test_clean_keeps_normal_code():
    code = "int password_length = 8;  // длина пароля"
    assert clean_secrets(code) == code


# --- check_ai_answer ---
def test_ai_fake_function_rejected():
    report = check_ai_answer("```c\nHAL_TIM_SetDeadTime(&htim1, 500);\n```")
    assert not report.ok


def test_ai_uncertainty_not_rejected():
    text = ("Возможно, дело в DTG. ```c\nTIM1->BDTR = 0;\n``` "
            "Проверь по даташиту RM0440 и измерь осциллографом.")
    report = check_ai_answer(text)
    assert report.ok
    assert not report.warnings


def test_ai_no_code_rejected():
    assert not check_ai_answer("Просто поверь, всё заработает.").ok


# --- check_bom ---
def test_bom_ok(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_text(
        "Designator,Value,Footprint,MPN,Qty,Stock,Price,Date\n"
        "U1,STM32G474RET6,LQFP-64,STM32G474RET6,1,yes,10,2026-12-17\n",
        encoding="utf-8")
    report = check_bom(p)
    assert report.ok and not report.warnings and report.rows == 1


def test_bom_missing_footprint(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_text("Designator,Value,Footprint,MPN\nR1,10k,,RC0603\n",
                 encoding="utf-8")
    report = check_bom(p)
    assert not report.ok


def test_bom_no_mpn_warns(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_text("Designator,Value,Footprint\nR1,10k,0603\n", encoding="utf-8")
    report = check_bom(p)
    assert not report.ok  # нет ни MPN, ни кода поставщика


# --- searx_filter ---
def test_query_secret_blocked():
    with pytest.raises(SecretInQuery):
        check_query("api_key=sk-1234567890abcdefghij")


def test_query_about_password_allowed():
    assert check_query("как хранить пароль в прошивке") != ""


# --- log_action ---
def test_log_action_jsonl_and_cleaning(tmp_path):
    p = tmp_path / "actions.jsonl"
    log_action("ivan", "START", "speed=100 password=secret1", p)
    record = json.loads(p.read_text(encoding="utf-8").strip())
    assert record["action"] == "START"
    assert "secret1" not in record["details"]
    with pytest.raises(ValueError):
        log_action("ivan", "EXPLODE", "", p)


# --- check_docs ---
def test_stale_docs(tmp_path):
    fresh = tmp_path / "fresh.md"
    old = tmp_path / "old.md"
    fresh.write_text("x", encoding="utf-8")
    old.write_text("x", encoding="utf-8")
    past = time.time() - 10 * 86400
    os.utime(old, (past, past))
    stale = [p.name for p, _ in stale_docs(tmp_path, max_age_days=7)]
    assert stale == ["old.md"]


# --- check_delivery ---
def test_delivery_roundtrip(tmp_path):
    root = tmp_path / "v1.0"
    (root / "gerber").mkdir(parents=True)
    (root / "release").mkdir()
    (root / "README.md").write_text("readme", encoding="utf-8")
    (root / "bom.csv").write_text("Designator\nU1\n", encoding="utf-8")
    (root / "gerber" / "top.gbr").write_text("gerber", encoding="utf-8")
    (root / "release" / "fw.bin").write_bytes(b"\x00\x01")
    (root / "board.kicad_sch").write_text("sch", encoding="utf-8")
    lines = []
    for f in sorted(root.rglob("*")):
        if f.is_file():
            lines.append(f"{sha256(f)}  {f.relative_to(root)}")
    (root / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    errors, _ = check_delivery(root)
    assert errors == []
    (root / "release" / "fw.bin").write_bytes(b"\x02")
    errors, _ = check_delivery(root)
    assert any("fw.bin" in e for e in errors)
