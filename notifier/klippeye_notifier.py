#!/usr/bin/env python3
"""
KlippEye push notifications.

Runs on the Raspberry next to Klipper and Moonraker and sends a push notification to the phone when something happens.
From version 1.6 (KlippEye 1.20.0) a notification goes out through every "channel" that is set up:
    ntfy       the free ntfy app (Android and iPhone) listening to a private random topic, on ntfy.sh or on a server of your
               own. Set up from the dashboard (Settings -> Notifications), nothing to build or sign up for.
    Firebase   Firebase Cloud Messaging to a KlippEye app built for your own Firebase project (service-account.json): the
               way of the releases before 1.20.0, still working as it was.
From version 1.7 (KlippEye 1.171.0) also Telegram, Discord, e-mail, Pushover and Gotify, set up from the dashboard too
(Settings -> Notifications -> More services); the ones that take a picture get the camera's photo with the text.
With no channel the service runs anyway: it still does the automatic pause / cancel chosen in the dashboard.
The events:

    error      Klipper in shutdown / error, or a print ending in error
    complete   print finished
    cancelled  print cancelled
    paused     print paused
    runout     filament runout: a filament sensor of Klipper says the filament is gone during a print; or a macro chosen in
               the dashboard (Settings -> Printer functions) announces a filament change ("KlippEye: filament change", written by
               the wrapper KlippEye puts in klippeye_macros.cfg); or a console line chosen there (by default "Printer paused
               due to filament runout!")
    ai_pause   the AI print monitor recommends a pause (verdict PAUSE)
    ai_cancel  the AI print monitor recommends cancelling (verdict CANCEL)
    phase_done the phase correction plugin finished a run (1.180.0): calibration, verification, failed or stopped
    phase_off  the plugin switched a motor's correction off (its profile no longer fits) or reports a fault (1.180.0)

From version 1.7 (KlippEye 1.38.0) the dashboard (Settings -> Notifications) also sets:
    · the text of each notification, with placeholders filled in when it goes out ({file}, {progress}, {layer},
      {elapsed}, {remaining}, {message}...; see PLACEHOLDERS);
    · how long a pause waits before it is announced;
    · notifications of your own ("rules"): print started, progress reached, little time left, a layer reached, a line in
      the console, a temperature reached.
The error notification carries Klipper's own message (the shutdown reason, the print's error, the last "!!" line).

It READS from Moonraker and from the backend (the Flask backend is not touched) and it needs nothing but Python 3:
no pip packages. The Google sign-in (OAuth2 with the service account key) is done here with the standard library only.

From version 1.1 it also follows the dashboard's settings menu. The dashboard keeps its settings in Moonraker's database
(namespace "klippeye", key "settings") and this service reads them every few seconds:
    · which notifications are on (they win over the "events" of notifier.json),
    · how the AI verdict is filtered (verdicts in a row, which defects count),
    · whether it may pause / cancel the print by itself when the AI says so (both OFF unless the person switches them on),
    · from version 1.3, the language of the notifications ("language": one of the dashboard's languages, see MESSAGES).
Pausing and cancelling are the only things it ever WRITES to the printer (Moonraker's /printer/print/pause and /cancel, which run
the PAUSE and CANCEL_PRINT macros like the dashboard buttons do), and it tells the dashboard it is alive by writing its own
key "notifier" (version, last sign of life, last automatic action) into the same namespace.

    python3 klippeye_notifier.py                 run (this is what the systemd service does)
    python3 klippeye_notifier.py --check         checks configuration, Moonraker, backend and the Google sign-in
    python3 klippeye_notifier.py --test          sends a test notification to the phone
    python3 klippeye_notifier.py --dry-run       runs, but prints the notifications instead of sending them

From version 1.2 it lives in ~/klippeye/notifier/ (the repository updated from the dashboard) and its settings in the data
folder (~/printer_data/klippeye/notifier.json). When an update replaces this very file the service notices it, checks that the
new file is valid Python and ends: systemd (Restart=always) starts the new version, so nobody has to restart it by hand.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import logging
import os
import queue
import re
import signal
import socket
import smtplib
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Any, Callable, Dict, List, Optional, Tuple

# 1.201.5: the progress rule is the backend's (standard library only). At the END of the path: nothing here is shadowed.
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "backend"))
from printers_peek import print_fraction  # noqa: E402

__version__ = "1.7"

LOG = logging.getLogger("klippeye-notifier")

# ---------------------------------------------------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------------------------------------------------

# The texts of the notifications, in each language the dashboard offers. The language is the one chosen in the dashboard
# (Settings -> Notifications, shared by every phone), else "language" in notifier.json, else English. A text written in
# notifier.json ("messages") always wins.
MESSAGES = {
    "en": {
        "error": "Printer error! Restart it.",
        "complete": "Print completed!",
        "cancelled": "Print cancelled!",
        "paused": "Printer paused!",
        "runout": "Filament run out, change the spool!",
        "ai_pause": "Print defects found, check and pause the print!",
        "ai_cancel": "Serious print defects found, check and cancel the print",
        # when the service paused / cancelled the print by itself (dashboard: AI monitor)
        "ai_pause_auto": "Print defects found: print paused automatically.",
        "ai_cancel_auto": "Serious print defects found: print cancelled automatically.",
        "test": "Test notification: everything works!",
        "monitor_blind": "The AI monitor cannot see the print (no picture from the camera). Check the camera.",
        "monitor_back": "The AI monitor sees the print again.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Phase correction: calibration finished",
        "phase_done_change": "Phase correction: calibration finished, motor vibration {message}",
        "phase_failed": "Phase correction: calibration failed: {message}",
        "phase_stopped": "Phase correction: calibration stopped",
        "phase_off": "Phase correction switched off for {message}",
        "phase_broken": "Phase correction switched off: {message}",
        "phase_verify_done": "Phase correction: verification finished",
        "phase_verify_change": "Phase correction: verification finished, motor vibration {message}",
        "phase_verify_failed": "Phase correction: verification failed: {message}",
        "phase_verify_stopped": "Phase correction: verification stopped",
        # 1.7: the error with Klipper's own message; the defaults of the notifications of your own
        "error_detail": "Printer error: {message}",
        "rule_started": "Print started: {file}",
        "rule_progress": "{file}: {progress}% done",
        "rule_remaining": "{file}: about {remaining} left",
        "rule_layer": "{file}: layer {layer} of {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater} at temperature: {temp}°C",
    },
    "it": {
        "error": "Stampante in errore! Riavviala.",
        "complete": "Stampa completata!",
        "cancelled": "Stampa annullata!",
        "paused": "Stampante in pausa!",
        "runout": "Filamento esaurito: cambia la bobina!",
        "ai_pause": "Difetti di stampa rilevati: controlla e metti in pausa la stampa!",
        "ai_cancel": "Difetti gravi rilevati: controlla e annulla la stampa",
        "ai_pause_auto": "Difetti di stampa rilevati: stampa messa in pausa automaticamente.",
        "ai_cancel_auto": "Difetti gravi di stampa rilevati: stampa annullata automaticamente.",
        "test": "Notifica di prova: tutto funziona!",
        "monitor_blind": "Il monitor IA non vede la stampa (nessuna immagine dalla telecamera). Controlla la telecamera.",
        "monitor_back": "Il monitor IA vede di nuovo la stampa.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Correzione di fase: calibrazione finita",
        "phase_done_change": "Correzione di fase: calibrazione finita, vibrazione del motore {message}",
        "phase_failed": "Correzione di fase: calibrazione fallita: {message}",
        "phase_stopped": "Correzione di fase: calibrazione fermata",
        "phase_off": "Correzione di fase spenta per {message}",
        "phase_broken": "Correzione di fase spenta: {message}",
        "phase_verify_done": "Correzione di fase: verifica finita",
        "phase_verify_change": "Correzione di fase: verifica finita, vibrazione del motore {message}",
        "phase_verify_failed": "Correzione di fase: verifica fallita: {message}",
        "phase_verify_stopped": "Correzione di fase: verifica fermata",
        "error_detail": "Stampante in errore: {message}",
        "rule_started": "Stampa avviata: {file}",
        "rule_progress": "{file}: {progress}% completato",
        "rule_remaining": "{file}: mancano circa {remaining}",
        "rule_layer": "{file}: layer {layer} di {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater} in temperatura: {temp}°C",
    },
    "es": {
        "error": "¡Impresora en error! Reiníciala.",
        "complete": "¡Impresión completada!",
        "cancelled": "¡Impresión cancelada!",
        "paused": "¡Impresora en pausa!",
        "runout": "¡Filamento agotado, cambia la bobina!",
        "ai_pause": "¡Defectos de impresión encontrados, comprueba y pausa la impresión!",
        "ai_cancel": "Defectos graves de impresión encontrados, comprueba y cancela la impresión",
        "ai_pause_auto": "Defectos de impresión encontrados: impresión pausada automáticamente.",
        "ai_cancel_auto": "Defectos graves de impresión encontrados: impresión cancelada automáticamente.",
        "test": "Notificación de prueba: ¡todo funciona!",
        "monitor_blind": "El monitor de IA no ve la impresión (sin imagen de la cámara). Revisa la cámara.",
        "monitor_back": "El monitor de IA vuelve a ver la impresión.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Corrección de fase: calibración terminada",
        "phase_done_change": "Corrección de fase: calibración terminada, vibración del motor {message}",
        "phase_failed": "Corrección de fase: la calibración falló: {message}",
        "phase_stopped": "Corrección de fase: calibración detenida",
        "phase_off": "Corrección de fase desactivada para {message}",
        "phase_broken": "Corrección de fase desactivada: {message}",
        "phase_verify_done": "Corrección de fase: verificación terminada",
        "phase_verify_change": "Corrección de fase: verificación terminada, vibración del motor {message}",
        "phase_verify_failed": "Corrección de fase: la verificación falló: {message}",
        "phase_verify_stopped": "Corrección de fase: verificación detenida",
        "error_detail": "Impresora en error: {message}",
        "rule_started": "Impresión iniciada: {file}",
        "rule_progress": "{file}: {progress}% hecho",
        "rule_remaining": "{file}: quedan unos {remaining}",
        "rule_layer": "{file}: capa {layer} de {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater} a temperatura: {temp}°C",
    },
    "de": {
        "error": "Druckerfehler! Starte ihn neu.",
        "complete": "Druck abgeschlossen!",
        "cancelled": "Druck abgebrochen!",
        "paused": "Drucker pausiert!",
        "runout": "Filament zu Ende, Spule wechseln!",
        "ai_pause": "Druckfehler gefunden, prüfen und den Druck pausieren!",
        "ai_cancel": "Schwere Druckfehler gefunden, prüfen und den Druck abbrechen",
        "ai_pause_auto": "Druckfehler gefunden: Druck automatisch pausiert.",
        "ai_cancel_auto": "Schwere Druckfehler gefunden: Druck automatisch abgebrochen.",
        "test": "Testbenachrichtigung: alles funktioniert!",
        "monitor_blind": "Der KI-Monitor sieht den Druck nicht (kein Bild von der Kamera). Prüfe die Kamera.",
        "monitor_back": "Der KI-Monitor sieht den Druck wieder.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Phasenkorrektur: Kalibrierung beendet",
        "phase_done_change": "Phasenkorrektur: Kalibrierung beendet, Motorvibration {message}",
        "phase_failed": "Phasenkorrektur: Kalibrierung fehlgeschlagen: {message}",
        "phase_stopped": "Phasenkorrektur: Kalibrierung gestoppt",
        "phase_off": "Phasenkorrektur ausgeschaltet für {message}",
        "phase_broken": "Phasenkorrektur ausgeschaltet: {message}",
        "phase_verify_done": "Phasenkorrektur: Überprüfung beendet",
        "phase_verify_change": "Phasenkorrektur: Überprüfung beendet, Motorvibration {message}",
        "phase_verify_failed": "Phasenkorrektur: Überprüfung fehlgeschlagen: {message}",
        "phase_verify_stopped": "Phasenkorrektur: Überprüfung gestoppt",
        "error_detail": "Druckerfehler: {message}",
        "rule_started": "Druck gestartet: {file}",
        "rule_progress": "{file}: {progress}% fertig",
        "rule_remaining": "{file}: noch etwa {remaining}",
        "rule_layer": "{file}: Schicht {layer} von {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater} auf Temperatur: {temp}°C",
    },
    "fr": {
        "error": "Imprimante en erreur ! Redémarrez-la.",
        "complete": "Impression terminée !",
        "cancelled": "Impression annulée !",
        "paused": "Imprimante en pause !",
        "runout": "Fin de filament, changez la bobine !",
        "ai_pause": "Défauts d'impression détectés, vérifiez et mettez l'impression en pause !",
        "ai_cancel": "Défauts d'impression graves détectés, vérifiez et annulez l'impression",
        "ai_pause_auto": "Défauts d'impression détectés : impression mise en pause automatiquement.",
        "ai_cancel_auto": "Défauts d'impression graves détectés : impression annulée automatiquement.",
        "test": "Notification de test : tout fonctionne !",
        "monitor_blind": "Le moniteur IA ne voit plus l'impression (pas d'image de la caméra). Vérifie la caméra.",
        "monitor_back": "Le moniteur IA voit de nouveau l'impression.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Correction de phase : calibration terminée",
        "phase_done_change": "Correction de phase : calibration terminée, vibration du moteur {message}",
        "phase_failed": "Correction de phase : échec de la calibration : {message}",
        "phase_stopped": "Correction de phase : calibration arrêtée",
        "phase_off": "Correction de phase désactivée pour {message}",
        "phase_broken": "Correction de phase désactivée : {message}",
        "phase_verify_done": "Correction de phase : vérification terminée",
        "phase_verify_change": "Correction de phase : vérification terminée, vibration du moteur {message}",
        "phase_verify_failed": "Correction de phase : échec de la vérification : {message}",
        "phase_verify_stopped": "Correction de phase : vérification arrêtée",
        "error_detail": "Imprimante en erreur : {message}",
        "rule_started": "Impression lancée : {file}",
        "rule_progress": "{file} : {progress}% fait",
        "rule_remaining": "{file} : environ {remaining} restant",
        "rule_layer": "{file} : couche {layer} sur {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater} à température : {temp}°C",
    },
    "pt": {
        "error": "Erro da impressora! Reinicie-a.",
        "complete": "Impressão concluída!",
        "cancelled": "Impressão cancelada!",
        "paused": "Impressora pausada!",
        "runout": "O filamento acabou, troque o carretel!",
        "ai_pause": "Defeitos de impressão encontrados, confira e pause a impressão!",
        "ai_cancel": "Defeitos graves de impressão encontrados, confira e cancele a impressão",
        "ai_pause_auto": "Defeitos de impressão encontrados: impressão pausada automaticamente.",
        "ai_cancel_auto": "Defeitos graves de impressão encontrados: impressão cancelada automaticamente.",
        "test": "Notificação de teste: tudo funciona!",
        "monitor_blind": "O monitor de IA não vê a impressão (sem imagem da câmera). Verifique a câmera.",
        "monitor_back": "O monitor de IA voltou a ver a impressão.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Correção de fase: calibração concluída",
        "phase_done_change": "Correção de fase: calibração concluída, vibração do motor {message}",
        "phase_failed": "Correção de fase: a calibração falhou: {message}",
        "phase_stopped": "Correção de fase: calibração interrompida",
        "phase_off": "Correção de fase desligada para {message}",
        "phase_broken": "Correção de fase desligada: {message}",
        "phase_verify_done": "Correção de fase: verificação concluída",
        "phase_verify_change": "Correção de fase: verificação concluída, vibração do motor {message}",
        "phase_verify_failed": "Correção de fase: a verificação falhou: {message}",
        "phase_verify_stopped": "Correção de fase: verificação interrompida",
        "error_detail": "Erro da impressora: {message}",
        "rule_started": "Impressão iniciada: {file}",
        "rule_progress": "{file}: {progress}% concluído",
        "rule_remaining": "{file}: faltam cerca de {remaining}",
        "rule_layer": "{file}: camada {layer} de {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater} na temperatura: {temp}°C",
    },
    "pl": {
        "error": "Błąd drukarki! Uruchom ją ponownie.",
        "complete": "Wydruk zakończony!",
        "cancelled": "Wydruk anulowany!",
        "paused": "Drukarka wstrzymana!",
        "runout": "Koniec filamentu, wymień szpulę!",
        "ai_pause": "Wykryto wady wydruku, sprawdź i wstrzymaj wydruk!",
        "ai_cancel": "Wykryto poważne wady wydruku, sprawdź i anuluj wydruk",
        "ai_pause_auto": "Wykryto wady wydruku: wydruk wstrzymany automatycznie.",
        "ai_cancel_auto": "Wykryto poważne wady wydruku: wydruk anulowany automatycznie.",
        "test": "Powiadomienie testowe: wszystko działa!",
        "monitor_blind": "Monitor AI nie widzi wydruku (brak obrazu z kamery). Sprawdź kamerę.",
        "monitor_back": "Monitor AI znów widzi wydruk.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Korekcja fazy: kalibracja zakończona",
        "phase_done_change": "Korekcja fazy: kalibracja zakończona, wibracje silnika {message}",
        "phase_failed": "Korekcja fazy: kalibracja nie powiodła się: {message}",
        "phase_stopped": "Korekcja fazy: kalibracja zatrzymana",
        "phase_off": "Korekcja fazy wyłączona dla {message}",
        "phase_broken": "Korekcja fazy wyłączona: {message}",
        "phase_verify_done": "Korekcja fazy: weryfikacja zakończona",
        "phase_verify_change": "Korekcja fazy: weryfikacja zakończona, wibracje silnika {message}",
        "phase_verify_failed": "Korekcja fazy: weryfikacja nie powiodła się: {message}",
        "phase_verify_stopped": "Korekcja fazy: weryfikacja zatrzymana",
        "error_detail": "Błąd drukarki: {message}",
        "rule_started": "Wydruk rozpoczęty: {file}",
        "rule_progress": "{file}: ukończono {progress}%",
        "rule_remaining": "{file}: zostało około {remaining}",
        "rule_layer": "{file}: warstwa {layer} z {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater}: osiągnięto temperaturę {temp}°C",
    },
    "zh": {
        "error": "打印机错误！请重启它。",
        "complete": "打印完成！",
        "cancelled": "打印已取消！",
        "paused": "打印机已暂停！",
        "runout": "耗材用完，请更换料盘！",
        "ai_pause": "发现打印缺陷，请检查并暂停打印！",
        "ai_cancel": "发现严重的打印缺陷，请检查并取消打印",
        "ai_pause_auto": "发现打印缺陷：打印已自动暂停。",
        "ai_cancel_auto": "发现严重的打印缺陷：打印已自动取消。",
        "test": "测试通知：一切正常！",
        "monitor_blind": "AI 监控看不到打印（摄像头没有画面）。请检查摄像头。",
        "monitor_back": "AI 监控又能看到打印了。",
        # 1.180.0: the phase correction plugin
        "phase_done": "相位校正：校准完成",
        "phase_done_change": "相位校正：校准完成，电机振动 {message}",
        "phase_failed": "相位校正：校准失败：{message}",
        "phase_stopped": "相位校正：校准已停止",
        "phase_off": "相位校正已关闭：{message}",
        "phase_broken": "相位校正已关闭：{message}",
        "phase_verify_done": "相位校正：验证完成",
        "phase_verify_change": "相位校正：验证完成，电机振动 {message}",
        "phase_verify_failed": "相位校正：验证失败：{message}",
        "phase_verify_stopped": "相位校正：验证已停止",
        "error_detail": "打印机错误：{message}",
        "rule_started": "打印已开始：{file}",
        "rule_progress": "{file}：已完成 {progress}%",
        "rule_remaining": "{file}：剩余约 {remaining}",
        "rule_layer": "{file}：第 {layer} / {total_layers} 层",
        "rule_line": "{line}",
        "rule_temp": "{heater} 已达到温度：{temp}°C",
    },
    "ru": {
        "error": "Ошибка принтера! Перезапустите его.",
        "complete": "Печать завершена!",
        "cancelled": "Печать отменена!",
        "paused": "Принтер на паузе!",
        "runout": "Филамент закончился, смените катушку!",
        "ai_pause": "Найдены дефекты печати, проверьте и поставьте печать на паузу!",
        "ai_cancel": "Найдены серьёзные дефекты печати, проверьте и отмените печать",
        "ai_pause_auto": "Найдены дефекты печати: печать автоматически поставлена на паузу.",
        "ai_cancel_auto": "Найдены серьёзные дефекты печати: печать автоматически отменена.",
        "test": "Тестовое уведомление: всё работает!",
        "monitor_blind": "ИИ-монитор не видит печать (нет изображения с камеры). Проверьте камеру.",
        "monitor_back": "ИИ-монитор снова видит печать.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Коррекция фазы: калибровка завершена",
        "phase_done_change": "Коррекция фазы: калибровка завершена, вибрация мотора {message}",
        "phase_failed": "Коррекция фазы: калибровка не удалась: {message}",
        "phase_stopped": "Коррекция фазы: калибровка остановлена",
        "phase_off": "Коррекция фазы отключена для {message}",
        "phase_broken": "Коррекция фазы отключена: {message}",
        "phase_verify_done": "Коррекция фазы: проверка завершена",
        "phase_verify_change": "Коррекция фазы: проверка завершена, вибрация мотора {message}",
        "phase_verify_failed": "Коррекция фазы: проверка не удалась: {message}",
        "phase_verify_stopped": "Коррекция фазы: проверка остановлена",
        "error_detail": "Ошибка принтера: {message}",
        "rule_started": "Печать начата: {file}",
        "rule_progress": "{file}: выполнено {progress}%",
        "rule_remaining": "{file}: осталось около {remaining}",
        "rule_layer": "{file}: слой {layer} из {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater}: температура достигнута, {temp}°C",
    },
    "uk": {
        "error": "Помилка принтера! Перезапустіть його.",
        "complete": "Друк завершено!",
        "cancelled": "Друк скасовано!",
        "paused": "Принтер на паузі!",
        "runout": "Філамент закінчився, замініть котушку!",
        "ai_pause": "Знайдено дефекти друку, перевірте й поставте друк на паузу!",
        "ai_cancel": "Знайдено серйозні дефекти друку, перевірте й скасуйте друк",
        "ai_pause_auto": "Знайдено дефекти друку: друк автоматично поставлено на паузу.",
        "ai_cancel_auto": "Знайдено серйозні дефекти друку: друк автоматично скасовано.",
        "test": "Тестове сповіщення: усе працює!",
        "monitor_blind": "ШІ-монітор не бачить друк (немає зображення з камери). Перевірте камеру.",
        "monitor_back": "ШІ-монітор знову бачить друк.",
        # 1.180.0: the phase correction plugin
        "phase_done": "Корекція фази: калібрування завершено",
        "phase_done_change": "Корекція фази: калібрування завершено, вібрація мотора {message}",
        "phase_failed": "Корекція фази: калібрування не вдалося: {message}",
        "phase_stopped": "Корекція фази: калібрування зупинено",
        "phase_off": "Корекція фази вимкнена для {message}",
        "phase_broken": "Корекція фази вимкнена: {message}",
        "phase_verify_done": "Корекція фази: перевірку завершено",
        "phase_verify_change": "Корекція фази: перевірку завершено, вібрація мотора {message}",
        "phase_verify_failed": "Корекція фази: перевірка не вдалася: {message}",
        "phase_verify_stopped": "Корекція фази: перевірку зупинено",
        "error_detail": "Помилка принтера: {message}",
        "rule_started": "Друк розпочато: {file}",
        "rule_progress": "{file}: виконано {progress}%",
        "rule_remaining": "{file}: залишилося близько {remaining}",
        "rule_layer": "{file}: шар {layer} з {total_layers}",
        "rule_line": "{line}",
        "rule_temp": "{heater}: температуру досягнуто, {temp}°C",
    },
}
LANGUAGES = tuple(MESSAGES)
DEFAULT_MESSAGES = MESSAGES["en"]


# the words that fill a notification's text when it goes out ({name}); an unknown one is left as it is
PLACEHOLDERS = ("file", "progress", "layer", "total_layers", "elapsed", "remaining", "message", "line", "heater", "temp", "target", "printer")
PLACEHOLDER = re.compile(r"\{(\w+)\}")
HEATER_NAMES = {"en": {"extruder": "Nozzle", "heater_bed": "Bed"}, "it": {"extruder": "Ugello", "heater_bed": "Piatto"},
                "es": {"extruder": "Boquilla", "heater_bed": "Cama"}, "de": {"extruder": "Düse", "heater_bed": "Bett"},
                "fr": {"extruder": "Buse", "heater_bed": "Plateau"},
                "pt": {"extruder": "Bico", "heater_bed": "Mesa"},
                "pl": {"extruder": "Dysza", "heater_bed": "Stół"},
                "zh": {"extruder": "喷嘴", "heater_bed": "热床"},
                "ru": {"extruder": "Сопло", "heater_bed": "Стол"},
                "uk": {"extruder": "Сопло", "heater_bed": "Стіл"}}


def fill(text: str, values: Dict[str, Any]) -> str:
    """`text` with each {name} of PLACEHOLDERS replaced by its value ("" when it is not known now)."""
    def one(match: "re.Match[str]") -> str:
        name = match.group(1)
        if name not in PLACEHOLDERS:
            return match.group(0)
        value = values.get(name)
        return "" if value is None else str(value)
    return re.sub(r"\s{2,}", " ", PLACEHOLDER.sub(one, text)).strip(" :-·") or text


def duration_text(seconds: Optional[float]) -> Optional[str]:
    """3725 -> "1h 02m"; 300 -> "5 min"."""
    if seconds is None or seconds < 0:
        return None
    minutes = int(round(seconds / 60.0))
    return "%dh %02dm" % (minutes // 60, minutes % 60) if minutes >= 60 else "%d min" % minutes


def message_text(config: Dict[str, Any], language: Optional[str], key: str) -> str:
    """The text of a notification: the one written in notifier.json, else the one of `language` (else of the file's, else English)."""
    custom = (config.get("messages") or {}).get(key)
    if isinstance(custom, str) and custom.strip():
        return custom
    for lang in (language, config.get("language"), "en"):
        if lang in MESSAGES:
            return MESSAGES[lang][key]
    return DEFAULT_MESSAGES[key]


DEFAULT_CONFIG: Dict[str, Any] = {
    # where to read from (the Raspberry itself)
    "moonraker_url": "http://127.0.0.1:7125",
    "brain_url": "http://127.0.0.1:8085",  # the KlippEye service ("brain" is the stored name of the first releases)
    # Firebase: the key file downloaded from the Firebase console, and the private "topic" the phone listens to
    "service_account_file": "service-account.json",
    "project_id": "",  # empty: taken from the key file
    "topic": "",
    "title": "KlippEye",
    # which notifications are on
    "events": {key: True for key in ("error", "complete", "cancelled", "paused", "runout", "ai_pause", "ai_cancel", "phase_done", "phase_off")},
    "messages": {},  # your own texts, e.g. {"complete": "Done!"}: they win over the language's
    "language": "",  # "en", "it", "es", "de", "fr", "pt", "pl", "zh", "ru", "uk", "nl", "cs", "ja", "tr": used until the dashboard's choice is known
    # timing (seconds)
    "poll_seconds": 2,
    "ai_poll_seconds": 5,
    "settings_poll_seconds": 10,  # how often the dashboard's settings are read from Moonraker's database
    "heartbeat_seconds": 120,  # how often the service tells the dashboard it is alive
    "action_timeout_seconds": 90,  # pause / cancel run a Klipper macro that may take a while to finish
    "pause_grace_seconds": 4,  # a pause waits this long, in case a filament runout explains it
    "runout_pause_window_seconds": 90,
    "cooldown_seconds": {"error": 120, "runout": 60, "ai_pause": 180, "ai_cancel": 180, "paused": 15, "cancelled": 15, "complete": 15},
    "message_ttl_seconds": 6 * 3600,  # Google keeps a message this long when the phone is switched off / offline
    "retry_give_up_seconds": 3 * 3600,
    "retry_seconds": 5,  # first wait before sending again after a failure (then doubles, up to 60)
    # ntfy (1.6): the private topic the ntfy app listens to. Written by the dashboard (Settings -> Notifications) through
    # the backend; "token" is only for a server of your own that wants one; "click" is the page opened by tapping a notification
    "ntfy": {"enabled": False, "server": "https://ntfy.sh", "topic": "", "token": "", "click": ""},
    # 1.171.0: the other services, also written by the dashboard (Settings -> Notifications -> More services). "tls" of
    # the e-mail: "starttls" (port 587), "ssl" (465) or "none"
    "telegram": {"token": "", "chat_id": ""},
    "discord": {"webhook": ""},
    "email": {"host": "", "port": "", "tls": "starttls", "user": "", "password": "", "to": ""},
    "pushover": {"app_token": "", "user_key": ""},
    "gotify": {"server": "", "app_token": ""},
    # for tests only
    "fcm_url": "https://fcm.googleapis.com/v1/projects/{project}/messages:send",
}

# the Android notification channel (created by the app) and the importance of each kind of notification. The ids are the
# app's (alarms, warnings, print): the phone keeps the person's channel settings under them, so they never change
KIND_CHANNEL = {
    "custom": "avvisi",  # 1.7: a notification of your own; "custom_high" an important one
    "custom_high": "allarmi",
    "error": "allarmi",
    "runout": "allarmi",
    "ai_cancel": "allarmi",
    "ai_pause": "avvisi",
    "paused": "avvisi",
    "cancelled": "avvisi",
    "complete": "stampa",
    "test": "stampa",
    "monitor_blind": "avvisi",  # 1.157.0
    "monitor_back": "stampa",
    "phase_done": "stampa",  # 1.180.0
    "phase_off": "avvisi",
}


# ntfy: the priority (5 urgent ... 3 default) and the emoji tags of each kind of notification
KIND_NTFY = {
    "custom": (4, "bell"),
    "custom_high": (5, "loudspeaker"),
    "error": (5, "rotating_light"),
    "runout": (5, "warning"),
    "ai_cancel": (5, "x"),
    "ai_pause": (4, "pause_button"),
    "paused": (4, "pause_button"),
    "cancelled": (4, "stop_sign"),
    "complete": (3, "white_check_mark"),
    "test": (3, "bell"),
    "monitor_blind": (4, "see_no_evil"),  # 1.157.0
    "monitor_back": (3, "eyes"),
    "phase_done": (3, "white_check_mark"),  # 1.180.0
    "phase_off": (4, "warning"),
}
NTFY_TOPIC = re.compile(r"^[-_A-Za-z0-9]{1,64}$")


def merge(defaults: Dict[str, Any], given: Dict[str, Any]) -> Dict[str, Any]:
    """`given` over `defaults`, one level of dictionaries deep (so a config may list only the messages it changes)."""
    result = dict(defaults)
    for key, value in given.items():
        if isinstance(value, dict) and isinstance(defaults.get(key), dict):
            result[key] = {**defaults[key], **value}
        else:
            result[key] = value
    return result


def server_defaults(base: str) -> Dict[str, Any]:
    """1.175.0: the defaults, with the addresses of server.json in the data folder (written by install.sh --moonraker /
    --instance --port, read the same way by the backend). No file: Moonraker and the backend on this Raspberry, as always."""
    defaults = dict(DEFAULT_CONFIG)
    try:
        with open(os.path.join(base, "server.json"), "r", encoding="utf-8") as handle:
            server = json.load(handle)
    except FileNotFoundError:
        return defaults
    except (OSError, ValueError) as error:
        LOG.warning("server.json not used: %s", error)
        return defaults
    if not isinstance(server, dict):
        return defaults
    if re.fullmatch(r"https?://[^/\s]+", str(server.get("moonraker_url") or "")):
        defaults["moonraker_url"] = server["moonraker_url"]
    port = server.get("port")
    if type(port) is int and 1024 <= port <= 65535:
        defaults["brain_url"] = "http://127.0.0.1:%d" % port
    return defaults


def load_config(path: str, strict: bool = True) -> Dict[str, Any]:
    """The settings of notifier.json over the defaults. No file yet (1.6): the defaults, so the service runs with no channel.
    1.198.13: strict=False (the running service) logs a damaged file and uses the defaults too: the automatic pause must not wait for a typo to be fixed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            given = json.load(handle)
        if not isinstance(given, dict):
            raise ValueError("the file does not hold a JSON object")
    except FileNotFoundError:
        given = {}
    except (OSError, ValueError) as error:
        if strict:
            raise
        LOG.error("Cannot read %s (%s): starting with the defaults", path, error)
        given = {}
    unknown = [key for key in given if key not in DEFAULT_CONFIG and not key.startswith("_")]
    if unknown:
        LOG.warning("Unknown entries in %s (ignored): %s", path, ", ".join(unknown))
    base = os.path.dirname(os.path.abspath(path))
    config = merge(server_defaults(base), given)
    if not os.path.isabs(config["service_account_file"]):
        config["service_account_file"] = os.path.join(base, config["service_account_file"])
    config["_token_file"] = os.path.join(base, "internal.token")  # written by the backend (1.2.0): needed when the password is on
    config["_path"] = os.path.abspath(path)
    return config


def backend_headers(config: Dict[str, Any]) -> Dict[str, str]:
    """The internal token of the services on the Raspberry, if there is one (read every time: the backend may create it later)."""
    path = config.get("_token_file")
    if not path:
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            token = handle.read().strip()
    except OSError:
        return {}
    return {"X-KlippEye-Token": token} if token else {}


# ---------------------------------------------------------------------------------------------------------------------
# What happened: the watcher (pure logic, no network: it is given snapshots of the printer and says what to notify)
# ---------------------------------------------------------------------------------------------------------------------

@dataclass
class Notice:
    kind: str
    text: str
    sent_to: set = field(default_factory=set, compare=False, repr=False)  # the channels that already have it (retries skip them)
    picture: Optional[bytes] = field(default=None, compare=False, repr=False)  # 1.171.0: the camera's photo (b"": none); None: not asked yet


@dataclass
class AiVerdict:
    key: str  # changes with every new analysis
    action: str  # "CONTINUE" | "PAUSE" | "CANCEL" | ""
    defects: Optional[Dict[str, Tuple[bool, float]]] = None  # {"spaghetti": (detected, confidence %), ...}; None: the verdict has no details
    local: Optional[str] = None  # 1.141.0: None for an online AI's verdict; for the local model's alone, why no online AI judged ("off", "unavailable", "" if not said)
    min_confidence: int = 0  # 1.198.9: the backend's minimum confidence when the verdict was made; a defect counts only at or above it
    age: Optional[float] = None  # 1.198.13: seconds since the backend made it (None: not known)


@dataclass
class Action:
    kind: str  # "pause" | "cancel"


@dataclass
class Snapshot:
    klippy: Optional[str] = None  # "ready" "startup" "shutdown" "error" "disconnected" ... (None: Moonraker not reachable)
    print_state: Optional[str] = None  # "standby" "printing" "paused" "complete" "cancelled" "error" (None: unknown)
    lines: List[Tuple[float, str]] = field(default_factory=list)  # recent console lines: (time, text)
    monitor_blind: Optional[bool] = None  # 1.157.0: the AI monitor cannot see the print (no camera picture / Moonraker silent); None: not known
    phase: Optional[Dict[str, Any]] = None  # 1.180.0: Klipper's "phase_correction" status (last_run, profile_ok, profile_problems, broken); None: no such object
    phase_change: Optional[str] = None  # 1.180.0: the motor vibration change of the verify report of phase["last_run"], as text ("−84 %"); None: no report
    ai: Optional[AiVerdict] = None  # None: backend not reachable or nothing to say
    settings: Optional[Dict[str, Any]] = None  # the dashboard's settings document; {} = nothing stored yet; None = not known (keep the last)
    sensors: Optional[Dict[str, bool]] = None  # filament sensors: {name: filament detected} (enabled ones only); None = not read
    # 1.7: what the texts and the rules need: file, print_duration, progress (0-1), layer, total_layers, print_message
    # (print_stats.message), klippy_message (why Klipper stopped), heaters {"extruder": (temp, target), "heater_bed": ...}
    info: Dict[str, Any] = field(default_factory=dict)


KLIPPY_ERRORS = ("shutdown", "error")
LOCAL_MAY_ACT = ("off", "unavailable")  # why the backend had no online AI for a verdict of the local model alone (1.141.0)
BLIND_STATUSES = ("no picture from the camera", "Moonraker does not answer")  # the backend's status of 1.148.0 (always English)
# 1.157.0: how long the monitor must stay blind before the person is told. A camera that drops a picture or two, or a
# Moonraker that restarts, mends itself in under a minute; a few minutes is a real fault worth a notice.
BLIND_AFTER_S = 180.0
RUNOUT_LINE = re.compile(r"paused due to filament runout", re.IGNORECASE)
FILAMENT_TAG = "KlippEye: filament change"  # written by the wrappers of backend/printer_macros.py

# ---- the dashboard's settings (Moonraker database, namespace "klippeye", key "settings")
DASH_NAMESPACE = "klippeye"
DASH_EVENTS = ("error", "complete", "cancelled", "paused", "runout", "ai_pause", "ai_cancel", "phase_done", "phase_off")
DASH_DEFECTS = ("spaghetti", "empty_bed", "layer_shift", "warping")
AI_CONFIRMATIONS = (1, 2, 3)


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _number_in(value: Any, allowed: Tuple[int, ...], default: int) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value in allowed else default


def dash_settings(raw: Any) -> Dict[str, Any]:
    """
    The part of the dashboard's settings this service uses, cleaned. The document is written by a browser, so nothing is
    trusted: a missing or wrong value is the default (every notification as in notifier.json, automatic actions OFF).
    """
    given = _dict(raw)
    notifications = _dict(given.get("notifications"))
    ai = _dict(given.get("ai"))
    defects = _dict(ai.get("defects"))
    return {
        "events": {name: notifications[name] for name in DASH_EVENTS if isinstance(notifications.get(name), bool)},
        "ai": {
            "auto_pause": ai.get("autoPause") is True,
            "auto_cancel": ai.get("autoCancel") is True,
            # 1.19: no confidence threshold here: the backend's (Settings -> AI monitor) is the only one, a verdict below
            # it already arrives as CONTINUE (an old "minConfidence" of the dashboard is ignored: two hid a real failure)
            "confirmations": _number_in(ai.get("confirmations"), AI_CONFIRMATIONS, 1),
            "defects": {name: defects.get(name) is not False for name in DASH_DEFECTS},
        },
        "language": given.get("language") if given.get("language") in LANGUAGES else None,
        "filament": filament_settings(_dict(_dict(given.get("functions")).get("filament"))),
        "notify": dict(notify_settings(_dict(given.get("notify"))), printer=str(_dict(given.get("printer")).get("name") or "")[:60]),
        "stamp": given.get("_t") if isinstance(given.get("_t"), (int, float)) and not isinstance(given.get("_t"), bool) else 0,
    }


RULE_KINDS = ("started", "progress", "remaining", "layer", "line", "temp")
RULE_HEATERS = ("extruder", "heater_bed")
RULES_MAX = 20
TEXT_MAX = 300


def notify_settings(given: Dict[str, Any]) -> Dict[str, Any]:
    """1.7: the texts of the notifications, the pause's delay and the notifications of your own, cleaned."""
    texts = {key: value.strip()[:TEXT_MAX] for key, value in _dict(given.get("texts")).items()
             if key in DASH_EVENTS and isinstance(value, str) and value.strip()}
    delay = given.get("pauseDelay")
    rules = []
    for raw in given.get("rules") or []:
        rule = _dict(raw)
        kind = rule.get("kind")
        rid = rule.get("id")
        if kind not in RULE_KINDS or not isinstance(rid, str) or not re.match(r"^[a-z0-9-]{1,40}$", rid):
            continue
        value = rule.get("value")
        if kind in ("progress", "remaining", "layer"):
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 < value <= (100 if kind == "progress" else 100000):
                continue
        elif kind == "line":
            if not isinstance(value, str) or not value.strip():
                continue
            value = value.strip()[:120]
        elif kind == "temp":
            value = value if value in RULE_HEATERS else "heater_bed"
        else:
            value = None
        text = rule.get("text")
        rules.append({"id": rid, "kind": kind, "value": value, "on": rule.get("on") is not False, "high": rule.get("high") is True,
                      "text": text.strip()[:TEXT_MAX] if isinstance(text, str) and text.strip() else ""})
        if len(rules) >= RULES_MAX:
            break
    return {"texts": texts, "pause_delay": float(delay) if isinstance(delay, (int, float)) and not isinstance(delay, bool) and 0 <= delay <= 120 else None,
            "rules": rules, "printer": ""}


def filament_settings(given: Dict[str, Any]) -> Dict[str, Any]:
    """How a filament runout is recognised: the sensors (on unless switched off), and console phrases chosen in the dashboard."""
    phrases = [p.strip()[:120] for p in given.get("phrases") or [] if isinstance(p, str) and p.strip()][:10]
    return {"sensor": given.get("sensor") is not False, "phrases": phrases}


def phase_change_text(report: Any) -> Optional[str]:
    """1.180.0: "−84 %" from a verify report (by_arm.on.<motor>.disp_harm.total.change); several motors: "stepper_x −84 %, stepper_y −80 %"; None without a figure."""
    motors = _dict(_dict(_dict(report).get("by_arm")).get("on"))
    found = []
    for name, arm in motors.items():
        change = _dict(_dict(_dict(arm).get("disp_harm")).get("total")).get("change")
        if isinstance(change, (int, float)) and not isinstance(change, bool):
            found.append((name, "%s%d %%" % ("+" if round(change * 100) > 0 else "\u2212" if round(change * 100) < 0 else "", abs(round(change * 100)))))
    if not found:
        return None
    return found[0][1] if len(found) == 1 else ", ".join("%s %s" % one for one in found)


class Watcher:
    """
    Compares each snapshot with the previous one. Nothing is notified for what is already true when it starts (a print
    that finished yesterday, a verdict of the last print): the first value of each thing is only remembered.
    It does not touch the printer: what it wants done (pause, cancel) is handed over through take_actions(), and how that went
    comes back through report_action().
    """

    AUTO_QUIET_S = 180.0  # after pausing / cancelling by itself, the pause / cancel notice of the state change is not sent too

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.dash = dash_settings({})
        self.klippy: Optional[str] = None
        self.print_state: Optional[str] = None
        self.last_line_time: Optional[float] = None
        self.ai_key: Optional[str] = None
        self.ai_ready = False
        self.ai_levels: List[Tuple[int, bool]] = []  # what the last verdicts of this print recommended (0 none, 1 pause, 2 cancel), and whether each may act by itself
        self.print_file = ""  # the file of the print now, to see the job queue go on to the next one
        self.last_info: Dict[str, Any] = {}  # the reading before this one (the text of a print that has just ended)
        self.auto_done = {"pause": False, "cancel": False}  # each automatic action happens at most once per print
        self.auto_at: Dict[str, float] = {}  # when the service paused / cancelled by itself
        self.last_action: Optional[Dict[str, Any]] = None  # for the dashboard: {"kind", "ok", "at"}
        self.sent_at: Dict[str, float] = {}
        self.runout_notified_at = float("-inf")
        self.sensors: Optional[Dict[str, bool]] = None
        self.pending_pause: Optional[float] = None
        self.info: Dict[str, Any] = {}  # 1.7: the last file / progress / layer / heaters read (for the texts)
        self.fired: set = set()  # the rules that went out during this print (once each)
        self.heat_seen: Dict[str, Tuple[float, bool]] = {}  # heater -> (target, reached) of the temperature rules
        self.last_error_line = ""
        self.blind_since: Optional[float] = None  # 1.157.0: since when the monitor has been blind in this print
        self.blind_told = False
        self.phase: Optional[Dict[str, Any]] = None  # 1.180.0: the last phase_correction status; None until the first one (that one is only remembered)
        self._actions: List[Action] = []
        self._results: List[Tuple[str, Optional[bool]]] = []
        self.pending_action: Dict[str, float] = {}  # 1.198.13: kind -> when its answer was lost
        self._lock = threading.Lock()

    # -- helpers
    def _enabled(self, kind: str) -> bool:
        chosen = self.dash["events"].get(kind)  # the dashboard's switch, when it has one
        return chosen if chosen is not None else bool(self.config["events"].get(kind, True))

    def _values(self, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """What the placeholders of the texts become now."""
        info = self.info
        progress = info.get("progress")
        elapsed = info.get("print_duration")
        remaining = elapsed / progress * (1 - progress) if progress and progress > 0.01 and elapsed else None
        name = info.get("file") or ""
        values = {
            "file": os.path.splitext(os.path.basename(name))[0] if name else "",
            "progress": int(round(progress * 100)) if isinstance(progress, (int, float)) else None,
            "layer": info.get("layer"),
            "total_layers": info.get("total_layers"),
            "elapsed": duration_text(elapsed),
            "remaining": duration_text(remaining),
            "message": "",
            "printer": self.dash["notify"].get("printer") or self.config.get("title") or "KlippEye",
        }
        values.update(extra or {})
        return values

    def _emit(self, kind: str, now: float, out: List[Notice], text_key: Optional[str] = None, extra: Optional[Dict[str, Any]] = None, repeat: bool = False) -> bool:
        """Adds the notice unless it is switched off or the same kind went out a moment ago (repeat: the result of an automatic action is always told)."""
        if not self._enabled(kind):
            return False
        cooldown = float(self.config["cooldown_seconds"].get(kind, 0))
        if not repeat and now - self.sent_at.get(kind, float("-inf")) < cooldown:
            LOG.info("Notice '%s' not repeated (the same one just went out)", kind)
            return False
        self.sent_at[kind] = now
        key = text_key or kind
        values = self._values(extra)
        own = self.dash["notify"]["texts"].get(kind) if key == kind else None  # the dashboard's text for this notification
        if own:
            text = fill(own, values)
        elif kind == "error" and values.get("message") and not (self.config.get("messages") or {}).get("error"):
            text = fill(message_text(self.config, self.dash["language"], "error_detail"), values)
        else:
            text = fill(message_text(self.config, self.dash["language"], key), values)
        out.append(Notice(kind, text))
        return True

    def _error_message(self, snap: Snapshot) -> str:
        """Klipper's own words for an error: why it stopped, the print's error, else the last "!!" line of the console."""
        for text in (snap.info.get("klippy_message"), snap.info.get("print_message"), self.last_error_line):
            if isinstance(text, str) and text.strip():
                first = text.strip().splitlines()[0].strip()
                return re.sub(r"^!!\s*", "", first)[:200]
        return ""

    def _recent_auto(self, action: str, now: float) -> bool:
        return now - self.auto_at.get(action, float("-inf")) < self.AUTO_QUIET_S

    # -- what to do, and how it went
    def take_actions(self) -> List[Action]:
        """The pause / cancel the service has decided on since the last call (the caller does them)."""
        with self._lock:
            actions, self._actions = self._actions, []
        return actions

    def report_action(self, kind: str, ok: Optional[bool]) -> None:
        """Called (from any thread) when a pause / cancel has been tried (ok None: no answer in time)."""
        with self._lock:
            self._results.append((kind, ok))

    # -- the step
    def step(self, snap: Snapshot, now: float) -> List[Notice]:
        out: List[Notice] = []
        if snap.info:
            self.last_info, self.info = self.info, dict(snap.info)
        self._settings(snap)
        self._results_of_actions(now, out)
        self._klippy(snap, now, out)
        self._lines(snap, now, out)  # before the print state: the runout line comes before the pause it causes
        self._sensors(snap, now, out)
        self._print(snap, now, out)
        self._pause(snap, now, out)
        self._ai(snap, now, out)
        self._blind(snap, now, out)
        self._phase(snap, now, out)
        self._rules(snap, now, out)
        return out

    def _settings(self, snap: Snapshot) -> None:
        if snap.settings is None:
            return  # not known right now: what was last read stays
        fresh = dash_settings(snap.settings)
        if fresh != self.dash:
            LOG.info("Dashboard settings updated: notifications %s, language %s, automatic pause %s, automatic cancel %s, %d verdicts in a row",
                     ", ".join("%s=%s" % (k, "yes" if v else "no") for k, v in sorted(fresh["events"].items())) or "as in notifier.json",
                     fresh["language"] or "not chosen yet",
                     "YES" if fresh["ai"]["auto_pause"] else "no", "YES" if fresh["ai"]["auto_cancel"] else "no",
                     fresh["ai"]["confirmations"])
        self.dash = fresh

    ACTION_GRACE_S = 120.0  # 1.198.13: how long a pause / cancel with no answer may still turn out to have worked

    def _results_of_actions(self, now: float, out: List[Notice]) -> None:
        with self._lock:
            results, self._results = self._results, []
        for kind, ok in results:
            if ok is None:  # no answer in time (or the connection died after the POST): the macro may still be running, the state decides
                self.pending_action[kind] = now
            else:
                self._action_result(kind, ok, now, out)
        for kind, since in list(self.pending_action.items()):
            if self._action_shown(kind):
                del self.pending_action[kind]
                self._action_result(kind, True, now, out)
            elif now - since >= self.ACTION_GRACE_S:
                del self.pending_action[kind]
                self._action_result(kind, False, now, out)

    def _action_shown(self, kind: str) -> bool:
        return self.print_state in (("paused",) if kind == "pause" else ("cancelled", "standby"))

    def _action_result(self, kind: str, ok: bool, now: float, out: List[Notice]) -> None:
        # Klipper may answer late or with an error although the macro did its job: what the print is doing now decides
        ok = ok or self._action_shown(kind)
        self.last_action = {"kind": kind, "ok": ok, "at": int(time.time())}
        if ok:
            self._emit("ai_cancel" if kind == "cancel" else "ai_pause", now, out, "ai_cancel_auto" if kind == "cancel" else "ai_pause_auto", repeat=True)
        else:
            LOG.error("The automatic action '%s' failed: over to you", kind)
            self.auto_done[kind] = False  # a later verdict may try again
            self.ai_levels = []  # 1.198.13: the verdicts that led here are spent
            self._emit("ai_cancel" if kind == "cancel" else "ai_pause", now, out, repeat=True)  # the ordinary notice: "verify and ..."

    def _klippy(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        if snap.klippy is None:
            return  # Moonraker not reachable: nothing is known, nothing changes
        if self.klippy is not None and snap.klippy in KLIPPY_ERRORS and self.klippy not in KLIPPY_ERRORS:
            self._emit("error", now, out, extra={"message": self._error_message(snap)})
        self.klippy = snap.klippy
        if snap.klippy != "ready":
            # Klipper is down or restarting: what the print was doing is not known any more (after the restart the print
            # state is "standby", which must not be taken for a cancelled print)
            self.print_state = None
            self.pending_pause = None

    def _lines(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        if not snap.lines:
            if self.last_line_time is None and snap.klippy is not None:
                self.last_line_time = 0.0  # an empty console: every line from now on is new
            return
        newest = max(time_ for time_, _ in snap.lines)
        if self.last_line_time is None:
            self.last_line_time = newest  # what was already there when we started is not news
            return
        if newest < self.last_line_time - 5:
            self.last_line_time = newest  # the clock of the Raspberry went back (time sync): start over from here
            return
        fresh = [text for time_, text in snap.lines if time_ > self.last_line_time]
        self.last_line_time = max(self.last_line_time, newest)
        for text in fresh:
            if text.lstrip().startswith("!!"):
                self.last_error_line = text
        self._rule_lines(fresh, now, out)
        phrases = [p.lower() for p in self.dash.get("filament", {}).get("phrases", [])]
        if any(RUNOUT_LINE.search(text) or FILAMENT_TAG.lower() in text.lower() or any(p in text.lower() for p in phrases) for text in fresh):
            self._runout(now, out)

    def _runout(self, now: float, out: List[Notice]) -> None:
        if now - self.runout_notified_at < 30:
            return  # the sensor and the macro of the same change: one notice
        if self._emit("runout", now, out):
            self.runout_notified_at = now

    def _sensors(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        """A filament sensor that goes from "filament" to "no filament" while printing (or paused) is a runout."""
        if snap.sensors is None:
            return
        before, self.sensors = self.sensors, dict(snap.sensors)
        if before is None or not self.dash.get("filament", {}).get("sensor", True) or self.print_state not in ("printing", "paused"):
            return
        if any(before.get(name) is True and detected is False for name, detected in snap.sensors.items()):
            self._runout(now, out)

    def _print(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        state = snap.print_state
        if state is None or snap.klippy not in (None, "ready"):
            return
        previous = self.print_state
        if previous is not None and state != previous:
            if state != "paused":
                self.pending_pause = None  # it went on printing (or stopped) before the pause notice was due
            if state == "printing" and previous not in ("paused", "printing"):
                self._new_print(now, out)
            if state == "complete":
                self._emit("complete", now, out)
            elif state == "cancelled" or (state == "standby" and previous in ("printing", "paused")):
                if not self._recent_auto("cancel", now):  # when the service cancelled by itself, its own notice says so
                    self._emit("cancelled", now, out)
            elif state == "error":
                self._emit("error", now, out, extra={"message": self._error_message(snap)})
            elif state == "paused" and previous == "printing":
                if not self._recent_auto("pause", now):
                    self.pending_pause = now
        elif state == "printing" and previous == "printing" and self.print_file and self.info.get("file") not in (None, "", self.print_file):
            # 1.141.0: the job queue went on to the next file between two polls: the first one is done, the next is a new print
            now_info, self.info = self.info, self.last_info  # the notice speaks of the print that ended
            self._emit("complete", now, out)
            self.info = now_info
            self._new_print(now, out)
        self.print_file = self.info.get("file") or self.print_file
        self.print_state = state

    def _new_print(self, now: float, out: List[Notice]) -> None:
        self.ai_levels = []  # a new print: the verdicts of the last one do not count, and the automatic actions are available again
        self.auto_done = {"pause": False, "cancel": False}
        self.fired = set()  # and the rules may go out again
        self._rule_event("started", now, out)

    def _pause(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        """A pause is announced a few seconds late: if a filament runout caused it, that is the notice that goes out."""
        if self.pending_pause is None:
            return
        window = float(self.config["runout_pause_window_seconds"])
        if now - self.runout_notified_at <= window:
            self.pending_pause = None
        elif now - self.pending_pause >= (self.dash["notify"]["pause_delay"] if self.dash["notify"]["pause_delay"] is not None else float(self.config["pause_grace_seconds"])):
            self.pending_pause = None
            self._emit("paused", now, out)

    # -- the notifications of your own (1.7)
    def _rule_notice(self, rule: Dict[str, Any], now: float, out: List[Notice], extra: Optional[Dict[str, Any]] = None) -> None:
        key = "rule:" + rule["id"]
        if rule["kind"] in ("line", "temp") and now - self.sent_at.get(key, float("-inf")) < 30:
            return  # the same line / heater twice in a moment: one notice
        self.sent_at[key] = now
        text = rule["text"] or message_text(self.config, self.dash["language"], "rule_" + rule["kind"])
        out.append(Notice("custom_high" if rule["high"] else "custom", fill(text, self._values(extra))))

    def _active_rules(self, kind: str) -> List[Dict[str, Any]]:
        return [rule for rule in self.dash["notify"]["rules"] if rule["on"] and rule["kind"] == kind]

    def _rule_event(self, kind: str, now: float, out: List[Notice]) -> None:
        for rule in self._active_rules(kind):
            self._rule_notice(rule, now, out)

    def _rule_lines(self, fresh: List[str], now: float, out: List[Notice]) -> None:
        for rule in self._active_rules("line"):
            needle = str(rule["value"]).lower()
            hit = next((text for text in fresh if needle in text.lower()), None)
            if hit is not None:
                self._rule_notice(rule, now, out, {"line": re.sub(r"^(//|echo:|!!)\s*", "", hit.strip())[:200]})

    def _rules(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        """Progress, time left and layer: once a print, while it prints; temperatures: when a heater reaches its target."""
        info = snap.info
        if self.print_state == "printing":
            progress = info.get("progress")
            elapsed = info.get("print_duration")
            for rule in self._active_rules("progress") + self._active_rules("remaining") + self._active_rules("layer"):
                if rule["id"] in self.fired:
                    continue
                if rule["kind"] == "progress":
                    hit = isinstance(progress, (int, float)) and progress * 100 >= rule["value"]
                elif rule["kind"] == "remaining":
                    hit = isinstance(progress, (int, float)) and progress > 0.02 and bool(elapsed) and elapsed / progress * (1 - progress) <= rule["value"] * 60
                else:
                    hit = isinstance(info.get("layer"), int) and info["layer"] >= rule["value"]
                if hit:
                    self.fired.add(rule["id"])
                    self._rule_notice(rule, now, out)
        heaters = info.get("heaters") or {}
        for name, reading in heaters.items():
            temp, target = reading
            before = self.heat_seen.get(name)
            reached = target > 0 and temp >= target - 1.5
            self.heat_seen[name] = (target, reached)
            if before is None or not reached or (before[0] == target and before[1]):
                continue  # the first reading is not news; already there for this target
            for rule in self._active_rules("temp"):
                if rule["value"] == name:
                    names = HEATER_NAMES.get(self.dash["language"] or self.config.get("language") or "en", HEATER_NAMES["en"])
                    self._rule_notice(rule, now, out, {"heater": names.get(name, name), "temp": int(round(temp)), "target": int(round(target))})

    # -- the AI monitor
    def _blind(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        """1.157.0: one notice when the monitor has been blind for BLIND_AFTER_S during a print, one when it sees again. Never touches the printer."""
        if self.print_state not in ("printing", "paused"):
            self.blind_since, self.blind_told = None, False  # no print: nothing to watch, and no 'sees again' for a print that ended
            return
        if snap.monitor_blind is None:
            return  # not known right now: what was last read stays
        if snap.monitor_blind:
            self.blind_since = now if self.blind_since is None else self.blind_since
            if not self.blind_told and now - self.blind_since >= BLIND_AFTER_S:
                self.blind_told = self._emit("monitor_blind", now, out)
        else:
            self.blind_since = None
            if self.blind_told:
                self.blind_told = False
                self._emit("monitor_back", now, out)

    def _phase(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        """1.180.0: a run of the phase correction plugin ends (its last_run gets a new "finished"), a motor's profile stops fitting, or the plugin breaks."""
        new = snap.phase
        if new is None:
            return  # no plugin, or Klipper not ready: what was last read stays
        old, self.phase = self.phase, new
        if old is None:
            return  # the first reading only records
        run, before = _dict(new.get("last_run")), _dict(old.get("last_run"))
        if run.get("finished") is not None and run.get("finished") != before.get("finished"):
            message = str(run.get("error") or "").strip()[:200]
            verify = str(run.get("mode") or "").startswith("verif")  # the texts say «verification» for a verification
            text = lambda calibration, verification: verification if verify else calibration
            if run.get("stopped"):
                self._emit("phase_done", now, out, text("phase_stopped", "phase_verify_stopped"))
            elif run.get("ok") is False or message:
                self._emit("phase_done", now, out, text("phase_failed", "phase_verify_failed"), {"message": message})  # fill() drops the colon of an empty message
            elif snap.phase_change:
                self._emit("phase_done", now, out, text("phase_done_change", "phase_verify_change"), {"message": snap.phase_change})
            else:
                self._emit("phase_done", now, out, text("phase_done", "phase_verify_done"))
        if old.get("profile_ok") is True and new.get("profile_ok") is False:
            problems = {name: [str(one) for one in found] for name, found in _dict(new.get("profile_problems")).items() if isinstance(found, list) and found}
            if problems:
                self._emit("phase_off", now, out, "phase_off", {"message": "; ".join("%s: %s" % (name, ", ".join(found)) for name, found in problems.items())})
            else:
                self._emit("phase_off", now, out, "phase_broken")  # the plugin named no motor: the text without a reason
        if new.get("broken") and not old.get("broken"):
            self._emit("phase_off", now, out, "phase_broken", {"message": new["broken"] if isinstance(new["broken"], str) else ""})

    def _level(self, verdict: AiVerdict) -> int:
        """0 nothing, 1 pause, 2 cancel: what the verdict recommends once the dashboard's filters have been applied."""
        action = verdict.action.upper()
        first = re.match(r"\W*(CANCEL|PAUSE)", action)  # 1.198.9: the first word only; written twice with normalize_action in backend/ai_verdict.py
        level = {"CANCEL": 2, "PAUSE": 1}.get(first.group(1), 0) if first else 0
        ai = self.dash["ai"]
        if level and not all(ai["defects"].values()) and verdict.defects:  # without details (plain words): nothing to filter on
            counts = [name for name, (detected, confidence) in verdict.defects.items()
                      if detected and confidence >= verdict.min_confidence and ai["defects"].get(name, True)]
            if not counts:
                LOG.info("AI verdict '%s' ignored: no defect passes the dashboard's filters", action)
                return 0
        return level

    def _ai(self, snap: Snapshot, now: float, out: List[Notice]) -> None:
        verdict = snap.ai
        if verdict is None:
            return
        if not self.ai_ready:
            self.ai_ready = True
            self.ai_key = verdict.key
            # 1.198.13: a verdict made while this service restarted is told (never acted on): the person decides
            # (a clock stepped back gives a negative age: not fresh)
            if verdict.age is not None and 0 <= verdict.age < 60 and self.print_state in ("printing", "paused"):
                level = self._level(verdict)
                if level:
                    self._emit("ai_cancel" if level == 2 else "ai_pause", now, out)
            return
        if verdict.key == self.ai_key:
            return
        self.ai_key = verdict.key
        if self.print_state not in (None, "printing", "paused"):
            self.ai_levels = []
            return  # a verdict that arrives when no print is running is of no use
        # 1.141.0: the local model alone may stop the print only when no online AI could judge (switched off, or no service can answer)
        self.ai_levels = (self.ai_levels + [(self._level(verdict), verdict.local is None or verdict.local in LOCAL_MAY_ACT)])[-3:]
        need = self.dash["ai"]["confirmations"]
        recent = self.ai_levels[-need:]
        if len(recent) < need or min(level for level, _ in recent) == 0:
            return  # not enough verdicts in a row yet
        level = min(level for level, _ in recent)
        kind = "ai_cancel" if level == 2 else "ai_pause"
        ai = self.dash["ai"]
        act: Optional[str] = None
        if level == 2 and ai["auto_cancel"] and not self.auto_done["cancel"] and self.print_state in ("printing", "paused"):
            act = "cancel"
        elif ai["auto_pause"] and not self.auto_done["pause"] and self.print_state == "printing" and not (level == 2 and ai["auto_cancel"]):
            act = "pause"  # also for a CANCEL verdict while the automatic cancel is off: pausing is the careful half
        if act is None or not all(may for _, may in recent):
            self._emit(kind, now, out)  # told, not done: the person decides
            return
        LOG.info("AI verdict '%s' confirmed (%d in a row): doing '%s' by myself", "CANCEL" if level == 2 else "PAUSE", need, act)
        self.auto_done[act] = True
        self.auto_at[act] = now
        with self._lock:
            self._actions.append(Action(act))


# ---------------------------------------------------------------------------------------------------------------------
# Reading the printer (Moonraker) and the AI monitor (the backend)
# ---------------------------------------------------------------------------------------------------------------------

def http_json(url: str, method: str = "GET", body: Any = None, headers: Optional[Dict[str, str]] = None,
              timeout: float = 5.0, form: bool = False) -> Tuple[int, Any]:
    """(status, decoded JSON or text). Network failures raise OSError; HTTP errors are returned, not raised."""
    data = None
    request_headers = dict(headers or {})
    if isinstance(body, bytes):  # 1.171.0: a body already made (multipart), its Content-Type in `headers`
        data = body
    elif body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            data = json.dumps(body).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    text = raw.decode("utf-8", errors="replace")
    try:
        return status, json.loads(text)
    except ValueError:
        return status, text


def ai_action(response: Dict[str, Any]) -> str:
    """The action ("CONTINUE" | "PAUSE" | "CANCEL") of a /api/print/last_analysis answer ("" when it has none)."""
    analysis = response.get("analysis")
    action = analysis.get("action") if isinstance(analysis, dict) else None
    return action.strip().upper() if isinstance(action, str) else ""


def ai_min_confidence(response: Dict[str, Any]) -> int:
    """1.198.9: the minimum confidence the backend applied (0 when it says none, as for the local model's verdict)."""
    value = response.get("min_confidence")
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def ai_age(response: Dict[str, Any]) -> Optional[float]:
    """1.198.13: seconds since the backend made the verdict (its timestamp is local time), None when it cannot be read."""
    try:
        return time.time() - time.mktime(time.strptime(str(response.get("timestamp")), "%Y-%m-%d %H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def ai_local(response: Dict[str, Any]) -> Optional[str]:
    """1.141.0: None for an online AI's verdict; for the local model's alone, the backend's reason for having no online AI ("" when it does not say)."""
    analysis = response.get("analysis")
    if isinstance(analysis, dict) and analysis.get("local_only") is True:
        reason = analysis.get("local_reason")
        return reason if isinstance(reason, str) else ""
    return None


def ai_defects(response: Dict[str, Any]) -> Optional[Dict[str, Tuple[bool, float]]]:
    """
    {"spaghetti": (detected, confidence %), ...} of a /api/print/last_analysis answer's verdict object.
    None when the verdict carries no details.
    """
    analysis = response.get("analysis")
    if not isinstance(analysis, dict):
        return None
    found: Dict[str, Tuple[bool, float]] = {}
    for name in DASH_DEFECTS:
        entry = analysis.get(name)
        if isinstance(entry, dict):
            confidence = entry.get("confidence")
            found[name] = (entry.get("detected") is True, float(confidence) if isinstance(confidence, (int, float)) and not isinstance(confidence, bool) else 0.0)
    return found or None


def printer_info(found: Dict[str, Any], metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """From Moonraker's objects: file, print_duration, progress, layer, total_layers, print_message, heaters."""
    stats = _dict(found.get("print_stats"))
    layers = _dict(stats.get("info"))
    number = lambda value: value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    sd, shown = _dict(found.get("virtual_sdcard")), number(_dict(found.get("display_status")).get("progress"))
    out: Dict[str, Any] = {
        "file": stats.get("filename") or "",
        "print_duration": number(stats.get("print_duration")),
        "progress": print_fraction(sd, metadata, shown) if number(sd.get("progress")) is not None or shown else None,
        "layer": layers.get("current_layer") if isinstance(layers.get("current_layer"), int) else None,
        "total_layers": layers.get("total_layer") if isinstance(layers.get("total_layer"), int) else None,
        "print_message": stats.get("message") if isinstance(stats.get("message"), str) else "",
        "heaters": {},
    }
    for name in RULE_HEATERS:
        heater = _dict(found.get(name))
        if number(heater.get("temperature")) is not None and number(heater.get("target")) is not None:
            out["heaters"][name] = (float(heater["temperature"]), float(heater["target"]))
    return out


class PrinterReader:
    def __init__(self, config: Dict[str, Any]) -> None:
        self.moonraker = config["moonraker_url"].rstrip("/")
        self.backend_url = config["brain_url"].rstrip("/")
        self.config = config
        self.ai_every = float(config["ai_poll_seconds"])
        self.settings_every = float(config["settings_poll_seconds"])
        self.action_timeout = float(config["action_timeout_seconds"])
        self._last_ai_at = float("-inf")
        self._last_settings_at = float("-inf")
        self._ai: Optional[AiVerdict] = None
        self._settings: Optional[Dict[str, Any]] = None
        self._monitor_blind: Optional[bool] = None
        self._metadata: Tuple[Any, Dict[str, Any]] = (None, {})  # ((name, size), Moonraker's metadata) of the last file
        self._metadata_at = 0.0
        self._reachable: Dict[str, bool] = {}
        self._sensors_known: Optional[List[str]] = None
        self._phase_run: Any = False  # 1.180.0: the "finished" of the last run seen, and its report's change (False: nothing read yet)
        self._phase_change: Optional[str] = None

    def _sensor_names(self) -> List[str]:
        """Klipper's filament sensors (asked once after every start of Klipper)."""
        if self._sensors_known is None:
            try:
                status, answer = http_json(self.moonraker + "/printer/objects/list")
                if status == 200 and isinstance(answer, dict):
                    objects = (answer.get("result") or {}).get("objects") or []
                    self._sensors_known = [o for o in objects if isinstance(o, str) and o.split(" ")[0] in ("filament_switch_sensor", "filament_motion_sensor")]
                else:
                    self._sensors_known = []  # an older Moonraker / a stand-in: no sensors (asked again after Klipper restarts)
            except OSError:
                return []
        return self._sensors_known or []

    def _file_metadata(self, filename: str, size: Any, ask: bool) -> Dict[str, Any]:
        """1.201.5: the printed file's metadata, read once per name and size; {} when there is none: «no metadata» is asked
        again after 60 s (Moonraker may still be reading a big file), no answer at the next call. `ask`: a print is running
        or paused."""
        if self._metadata[0] == (filename, size) and (self._metadata[1] or time.monotonic() - self._metadata_at < 60):
            return self._metadata[1]
        if not (ask and filename):
            return {}
        try:
            status, answer = http_json(self.moonraker + "/server/files/metadata?filename=" + urllib.parse.quote(filename, safe=""))
        except (OSError, ValueError, http.client.HTTPException):
            return {}
        if status not in (200, 404):
            return {}
        self._metadata, self._metadata_at = ((filename, size), _dict(_dict(answer).get("result"))), time.monotonic()
        return self._metadata[1]

    def _note(self, name: str, ok: bool, what: str) -> None:
        """Says (once) when something becomes unreachable or comes back."""
        before = self._reachable.get(name)  # None: the first time
        if before != ok and not (before is None and ok):
            if ok:
                LOG.info("%s reachable again", what)
            else:
                LOG.warning("%s not reachable", what)
        self._reachable[name] = ok

    def snapshot(self, now: float) -> Snapshot:
        snap = Snapshot()
        try:
            status, info = http_json(self.moonraker + "/printer/info")
            ok = status == 200 and isinstance(info, dict)
            self._note("moonraker", ok, "Moonraker")
            if ok:
                snap.klippy = str((info.get("result") or {}).get("state") or "") or None
                if snap.klippy in KLIPPY_ERRORS:
                    snap.info["klippy_message"] = str((info.get("result") or {}).get("state_message") or "")
        except OSError:
            self._note("moonraker", False, "Moonraker")
        if snap.klippy == "ready":
            sensors = self._sensor_names()
            try:
                query = "print_stats&virtual_sdcard=progress,file_position,file_size&display_status=progress&extruder=temperature,target&heater_bed=temperature,target&phase_correction=last_run,profile_ok,profile_problems,broken,results_root,results_path" + "".join("&" + urllib.parse.quote(name) for name in sensors)
                status, stats = http_json(self.moonraker + "/printer/objects/query?" + query)
                if status == 200 and isinstance(stats, dict):
                    found = (stats.get("result") or {}).get("status") or {}
                    snap.print_state = found.get("print_stats", {}).get("state") or None
                    stats_now = _dict(found.get("print_stats"))
                    snap.info.update(printer_info(found, self._file_metadata(stats_now.get("filename") or "", _dict(found.get("virtual_sdcard")).get("file_size"),
                                                                            snap.print_state in ("printing", "paused"))))
                    snap.phase = found.get("phase_correction") if isinstance(found.get("phase_correction"), dict) else None
                    snap.phase_change = self._read_phase_change(snap.phase)
                    snap.sensors = {name: bool(found[name].get("filament_detected")) for name in sensors
                                    if isinstance(found.get(name), dict) and found[name].get("enabled", True) is not False}
            except OSError:
                pass
        else:
            self._sensors_known = None  # Klipper restarts: its sensors are asked again (the configuration may have changed)
        if snap.klippy is not None:
            try:
                status, store = http_json(self.moonraker + "/server/gcode_store?count=100")
                if status == 200 and isinstance(store, dict):
                    for item in (store.get("result") or {}).get("gcode_store") or []:
                        if isinstance(item, dict) and isinstance(item.get("message"), str):
                            snap.lines.append((float(item.get("time") or 0), item["message"]))
            except (OSError, ValueError):
                pass
        if now - self._last_ai_at >= self.ai_every:
            self._last_ai_at = now
            self._ai = self._read_ai()
            self._monitor_blind = self._read_blind()
        snap.ai = self._ai
        snap.monitor_blind = self._monitor_blind
        if now - self._last_settings_at >= self.settings_every:
            self._last_settings_at = now
            fresh = self._read_settings()
            if fresh is not None:
                self._settings = fresh
        snap.settings = self._settings
        return snap

    def _read_phase_change(self, phase: Optional[Dict[str, Any]]) -> Optional[str]:
        """1.180.0: the report of a run that has just finished is read once (the file is in Moonraker's config root); the first status read only remembers."""
        run = _dict(_dict(phase).get("last_run"))
        finished = run.get("finished")
        if phase is None or finished == self._phase_run:
            return self._phase_change
        # shortcut: the report is read once, when "finished" appears; if the plugin writes it after that, the plain text goes out and it is not retried (unchecked: the plugin's source was not reachable)
        first, self._phase_run, self._phase_change = self._phase_run is False, finished, None
        name = os.path.basename(str(run.get("report") or ""))
        if first or finished is None or not name.startswith("verify-") or not name.endswith(".json"):
            return None
        path = phase.get("results_path") if "results_path" in phase else "phase_correction"
        url = "%s/server/files/%s" % (self.moonraker, "/".join(urllib.parse.quote(part) for part in [phase.get("results_root") or "config", *str(path or "").split("/"), name] if part))
        try:
            status, report = http_json(url)
        except OSError:
            return None
        self._phase_change = phase_change_text(report) if status == 200 else None
        return self._phase_change

    def _database_url(self, key: str, namespace: str = DASH_NAMESPACE) -> str:
        return "%s/server/database/item?namespace=%s&key=%s" % (self.moonraker, namespace, key)

    def _read_settings(self) -> Optional[Dict[str, Any]]:
        """The dashboard's settings document; {} when nothing is stored yet; None when it could not be read (the last one stays)."""
        try:
            status, answer = http_json(self._database_url("settings"))
        except OSError:
            return None
        if status == 200 and isinstance(answer, dict):
            value = (answer.get("result") or {}).get("value")
            return value if isinstance(value, dict) else {}
        if status == 404:
            return {}  # Moonraker answered: there is no such key (yet)
        return None

    def act(self, kind: str) -> Optional[bool]:
        """Pauses or cancels the print, as the dashboard buttons do (Moonraker runs the PAUSE / CANCEL_PRINT macro). True when Moonraker said yes, None when it did not answer in time."""
        try:
            status, answer = http_json("%s/printer/print/%s" % (self.moonraker, kind), "POST", timeout=self.action_timeout)
        except socket.timeout as error:
            LOG.error("Action '%s': no answer in time (%s)", kind, error)
            return None
        except OSError as error:
            LOG.error("Action '%s': Moonraker not reachable (%s)", kind, error)
            return False
        if status != 200:
            LOG.error("Action '%s': Moonraker answered %s: %s", kind, status, answer)
        return status == 200

    def write_status(self, payload: Dict[str, Any]) -> bool:
        """Tells the dashboard the service is alive (key "notifier" of the same namespace)."""
        try:
            status, _ = http_json(self.moonraker + "/server/database/item", "POST", {"namespace": DASH_NAMESPACE, "key": "notifier", "value": payload})
        except OSError:
            return False
        return status == 200

    def _read_blind(self) -> Optional[bool]:
        """1.157.0: does the backend's status say the monitor cannot see (None: the backend did not answer)."""
        try:
            status, response = http_json(self.backend_url + "/api/print/detector/status", headers=backend_headers(self.config))
        except OSError:
            return None
        if status != 200 or not isinstance(response, dict):
            return None
        return (response.get("stats") or {}).get("status") in BLIND_STATUSES

    def _read_ai(self) -> Optional[AiVerdict]:
        try:
            status, response = http_json(self.backend_url + "/api/print/last_analysis", headers=backend_headers(self.config))
        except OSError:
            self._note("backend", False, "The backend (AI analysis)")
            return None
        ok = status == 200 and isinstance(response, dict)
        self._note("backend", ok, "The backend (AI analysis)")
        if not ok:
            return None
        if not (response.get("ok", True) and response.get("has_analysis")):
            return AiVerdict(key="none", action="")
        key = str(response.get("timestamp")) + "|" + json.dumps(response.get("analysis"), sort_keys=True, ensure_ascii=False)
        return AiVerdict(key=key, action=ai_action(response), defects=ai_defects(response), local=ai_local(response),
                         min_confidence=ai_min_confidence(response), age=ai_age(response))


# ---------------------------------------------------------------------------------------------------------------------
# Signing in to Google (service account, RS256) with the standard library only
# ---------------------------------------------------------------------------------------------------------------------

def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def der_items(data: bytes) -> List[Tuple[int, bytes]]:
    """The (tag, content) of every DER element at the top level of `data`."""
    items = []
    position = 0
    while position < len(data):
        tag = data[position]
        length = data[position + 1]
        position += 2
        if length & 0x80:
            size = length & 0x7F
            length = int.from_bytes(data[position:position + size], "big")
            position += size
        items.append((tag, data[position:position + length]))
        position += length
    return items


def rsa_private_numbers(pem: str) -> Tuple[int, int]:
    """(modulus, private exponent) of an RSA private key in PEM ("BEGIN PRIVATE KEY" or "BEGIN RSA PRIVATE KEY")."""
    match = re.search(r"-----BEGIN (RSA )?PRIVATE KEY-----([A-Za-z0-9+/=\s]+)-----END (RSA )?PRIVATE KEY-----", pem)
    if not match:
        raise ValueError("the private key is not in the expected format")
    der = base64.b64decode("".join(match.group(2).split()))
    outer = der_items(der)
    if not outer or outer[0][0] != 0x30:
        raise ValueError("unreadable private key")
    fields = der_items(outer[0][1])
    if match.group(1) is None:
        # PKCS#8: version, algorithm, OCTET STRING holding the RSA key
        octets = [content for tag, content in fields if tag == 0x04]
        if not octets:
            raise ValueError("unreadable private key")
        fields = der_items(der_items(octets[0])[0][1])
    integers = [int.from_bytes(content, "big") for tag, content in fields if tag == 0x02]
    if len(integers) < 4:
        raise ValueError("unreadable private key")
    return integers[1], integers[3]  # version, n, e, d, ...


SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def rs256_sign(message: bytes, modulus: int, exponent: int) -> bytes:
    """RSASSA-PKCS1-v1_5 with SHA-256."""
    size = (modulus.bit_length() + 7) // 8
    digest_info = SHA256_PREFIX + hashlib.sha256(message).digest()
    padded = b"\x00\x01" + b"\xff" * (size - len(digest_info) - 3) + b"\x00" + digest_info
    return pow(int.from_bytes(padded, "big"), exponent, modulus).to_bytes(size, "big")


class GoogleToken:
    """Gives the access token for Firebase Cloud Messaging, asking Google for a new one when it is about to expire."""

    SCOPE = "https://www.googleapis.com/auth/firebase.messaging"

    def __init__(self, key_file: str) -> None:
        with open(key_file, "r", encoding="utf-8") as handle:
            account = json.load(handle)
        for needed in ("client_email", "private_key"):
            if not account.get(needed):
                raise ValueError("the key file has no '%s': is it the right file?" % needed)
        self.email = account["client_email"]
        self.project_id = account.get("project_id", "")
        self.token_uri = account.get("token_uri") or "https://oauth2.googleapis.com/token"
        self._numbers = rsa_private_numbers(account["private_key"])
        self._token = ""
        self._expires = 0.0
        self._lock = threading.Lock()

    def _assertion(self, now: float) -> str:
        header = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
        claims = b64url(json.dumps({"iss": self.email, "scope": self.SCOPE, "aud": self.token_uri, "iat": int(now), "exp": int(now) + 3600}, separators=(",", ":")).encode())
        signing_input = (header + "." + claims).encode("ascii")
        return header + "." + claims + "." + b64url(rs256_sign(signing_input, *self._numbers))

    def get(self, force: bool = False) -> str:
        with self._lock:
            now = time.time()
            if force or not self._token or now >= self._expires - 120:
                body = {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": self._assertion(now)}
                status, answer = http_json(self.token_uri, "POST", body, timeout=15, form=True)
                if status != 200 or not isinstance(answer, dict) or not answer.get("access_token"):
                    detail = (answer.get("error_description") or answer.get("error")) if isinstance(answer, dict) else answer
                    raise SendError("Google did not accept the key (%s: %s)" % (status, detail), retry=status >= 500 or status == 429)
                self._token = answer["access_token"]
                self._expires = now + float(answer.get("expires_in") or 3000)
            return self._token


# ---------------------------------------------------------------------------------------------------------------------
# Sending (Firebase Cloud Messaging HTTP v1)
# ---------------------------------------------------------------------------------------------------------------------

class SendError(Exception):
    def __init__(self, message: str, retry: bool = True) -> None:
        super().__init__(message)
        self.retry = retry


def build_message(config: Dict[str, Any], notice: Notice) -> Dict[str, Any]:
    """The FCM message: a notification the phone shows by itself (also with the app closed), on the right channel."""
    return {
        "message": {
            "topic": config["topic"],
            "notification": {"title": config["title"], "body": notice.text},
            "data": {"type": notice.kind},
            "android": {
                "priority": "HIGH",
                "ttl": "%ds" % int(config["message_ttl_seconds"]),
                "collapse_key": notice.kind,
                "notification": {
                    "channel_id": KIND_CHANNEL.get(notice.kind, "avvisi"),
                    "tag": notice.kind,
                    "sound": "default",
                    "notification_priority": "PRIORITY_HIGH",
                    "visibility": "PUBLIC",
                },
            },
        }
    }


class FcmSender:
    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.token = GoogleToken(config["service_account_file"])
        self.project = config["project_id"] or self.token.project_id
        if not self.project:
            raise ValueError("the Firebase project name (project_id) is missing")
        if not config["topic"]:
            raise ValueError("the configuration file has no 'topic'")
        self.url = config["fcm_url"].format(project=self.project)

    def send(self, notice: Notice) -> None:
        payload = build_message(self.config, notice)
        for attempt in (1, 2):
            try:
                status, answer = http_json(self.url, "POST", payload, {"Authorization": "Bearer " + self.token.get(force=attempt == 2)}, timeout=20)
            except OSError as error:
                raise SendError("network not reachable (%s)" % error) from error
            if status == 200:
                return
            if status == 401 and attempt == 1:
                continue  # the token was refused: ask for a new one and try again
            detail = ""
            if isinstance(answer, dict):
                detail = (answer.get("error") or {}).get("message", "") if isinstance(answer.get("error"), dict) else str(answer)
            retry = status in (429, 500, 502, 503, 504)
            raise SendError("Firebase answered %s: %s" % (status, detail or answer), retry=retry)


def firebase_ready(config: Dict[str, Any]) -> bool:
    """Firebase is set up: a topic and the key file it signs in with."""
    return bool(config.get("topic")) and os.path.isfile(config.get("service_account_file") or "")


def ntfy_ready(config: Dict[str, Any]) -> bool:
    one = config.get("ntfy") or {}
    return bool(one.get("enabled")) and bool(NTFY_TOPIC.match(str(one.get("topic") or ""))) and bool(one.get("server"))


def build_ntfy(config: Dict[str, Any], notice: Notice) -> Dict[str, Any]:
    """The ntfy message (JSON publishing: the texts may have any letter, which headers could not carry)."""
    one = config["ntfy"]
    priority, tag = KIND_NTFY.get(notice.kind, (3, "bell"))
    message = {"topic": one["topic"], "title": config["title"], "message": notice.text, "priority": priority, "tags": [tag]}
    if one.get("click"):
        message["click"] = one["click"]
    return message


class NtfySender:
    """Sends to an ntfy server (https://ntfy.sh by default): POST of a JSON message to the server's root."""

    def __init__(self, config: Dict[str, Any]) -> None:
        if not ntfy_ready(config):
            raise ValueError("ntfy is not set up (no topic)")
        self.config = config
        self.url = str(config["ntfy"]["server"]).rstrip("/") + "/"

    def send(self, notice: Notice) -> None:
        headers = {"User-Agent": "KlippEye-notifier/" + __version__}
        if self.config["ntfy"].get("token"):
            headers["Authorization"] = "Bearer " + str(self.config["ntfy"]["token"])
        try:
            status, answer = http_json(self.url, "POST", build_ntfy(self.config, notice), headers, timeout=20)
        except OSError as error:
            raise SendError("ntfy not reachable (%s)" % error) from error
        if 200 <= status < 300:
            return
        detail = answer.get("error", "") if isinstance(answer, dict) else str(answer)[:200]
        raise SendError("ntfy answered %s: %s" % (status, detail), retry=status in (429, 500, 502, 503, 504))


# ---------------------------------------------------------------------------------------------------------------------
# 1.171.0: Telegram, Discord, e-mail, Pushover, Gotify (the dashboard writes their settings: backend/notify_channels.py,
# whose READY repeats the *_ready rules below). The services that take a picture get the camera's photo.
# ---------------------------------------------------------------------------------------------------------------------

TELEGRAM_API = "https://api.telegram.org"
PUSHOVER_API = "https://api.pushover.net/1/messages.json"
PICTURE_CHANNELS = ("telegram", "discord", "email", "pushover")
SERVICE_TIMEOUT_S = 15  # each of the five; the backend's TEST_TIMEOUT_S waits for all of them in a row


def filled(config: Dict[str, Any], name: str, *keys: str) -> bool:
    one = config.get(name)
    return isinstance(one, dict) and all(str(one.get(key) or "").strip() for key in keys)


def telegram_ready(config: Dict[str, Any]) -> bool:
    return filled(config, "telegram", "token", "chat_id")


def discord_ready(config: Dict[str, Any]) -> bool:
    return filled(config, "discord", "webhook")


def email_ready(config: Dict[str, Any]) -> bool:
    return filled(config, "email", "host", "to")


def pushover_ready(config: Dict[str, Any]) -> bool:
    return filled(config, "pushover", "app_token", "user_key")


def gotify_ready(config: Dict[str, Any]) -> bool:
    return filled(config, "gotify", "server", "app_token")


def fetch_picture(config: Dict[str, Any]) -> bytes:
    """The camera's photo through the backend; b"" when there is none (the notice then goes out with its text only)."""
    request = urllib.request.Request(config["brain_url"].rstrip("/") + "/api/camera/snapshot", headers=backend_headers(config))
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = response.read(8 * 1024 * 1024)
            whole = not response.length  # bytes still announced but not come: the answer was cut short
            return data if whole and response.headers.get_content_type().startswith("image/") else b""
    except (OSError, ValueError, http.client.HTTPException):
        return b""


def multipart(fields: Dict[str, str], file: Optional[Tuple[str, bytes]] = None) -> Tuple[bytes, Dict[str, str]]:
    """A multipart/form-data body and its header; `file` = (field name, JPEG bytes)."""
    boundary = "klippeye-" + base64.b16encode(os.urandom(12)).decode()
    chunks = []
    for name, value in fields.items():
        chunks.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (boundary, name, value)).encode("utf-8"))
    if file:
        chunks.append(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="printer.jpg"\r\nContent-Type: image/jpeg\r\n\r\n' % (boundary, file[0])).encode() + file[1] + b"\r\n")
    chunks.append(("--%s--\r\n" % boundary).encode())
    return b"".join(chunks), {"Content-Type": "multipart/form-data; boundary=" + boundary}


def service_post(name: str, url: str, body: Any, headers: Optional[Dict[str, str]] = None) -> None:
    """POST to a service: a 2xx is sent; anything else a SendError with the service's own message."""
    try:
        status, answer = http_json(url, "POST", body, dict(headers or {}, **{"User-Agent": "KlippEye-notifier/" + __version__}), timeout=SERVICE_TIMEOUT_S)
    except (OSError, http.client.HTTPException) as error:
        if isinstance(error, http.client.InvalidURL):  # its text holds the address: handled below
            raise SendError("%s: the saved address cannot be used (%s)" % (name, type(error).__name__), retry=False) from error
        raise SendError("%s not reachable (%s)" % (name, type(error).__name__ if isinstance(error, http.client.HTTPException) else error)) from error  # a broken answer: retried
    except Exception as error:  # a saved address urllib cannot use: its text may hold the address and its secret, so it is not shown
        raise SendError("%s: the saved address cannot be used (%s)" % (name, type(error).__name__), retry=False) from error
    if 200 <= status < 300:
        return
    detail = str(answer)[:200]
    if isinstance(answer, dict):  # Telegram, Discord, Pushover, Gotify: each says it under its own key
        found = answer.get("description") or answer.get("message") or answer.get("errors") or answer.get("errorDescription") or answer.get("error")
        detail = ", ".join(found) if isinstance(found, list) else str(found or detail)
    raise SendError("%s answered %s: %s" % (name, status, detail), retry=status in (429, 500, 502, 503, 504))


def priority(notice: Notice) -> int:
    """5 urgent, 4 high, 3 default: the ntfy scale, which the other services are mapped from."""
    return KIND_NTFY.get(notice.kind, (3, ""))[0]


class TelegramSender:
    """A Telegram bot writes to a chat: sendPhoto with the text as caption, or sendMessage when there is no picture."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.url = "%s/bot%s/" % (TELEGRAM_API, str(config["telegram"]["token"]).strip())
        self.chat = str(config["telegram"]["chat_id"]).strip()

    def send(self, notice: Notice) -> None:
        text = "%s\n%s" % (self.config["title"], notice.text)
        if notice.picture:
            body, headers = multipart({"chat_id": self.chat, "caption": text}, ("photo", notice.picture))
            service_post("Telegram", self.url + "sendPhoto", body, headers)
        else:
            service_post("Telegram", self.url + "sendMessage", {"chat_id": self.chat, "text": text})


class DiscordSender:
    """A Discord webhook (a channel's Integrations): the text, and the picture as a file."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.url = str(config["discord"]["webhook"]).strip()

    def send(self, notice: Notice) -> None:
        content = {"content": "**%s**\n%s" % (self.config["title"], notice.text)}
        if notice.picture:
            body, headers = multipart({"payload_json": json.dumps(content)}, ("files[0]", notice.picture))
            service_post("Discord", self.url, body, headers)
        else:
            service_post("Discord", self.url, content)


class PushoverSender:
    """Pushover: application token + user key; an urgent notice is sent with high priority, the picture as attachment."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.one = config["pushover"]

    def send(self, notice: Notice) -> None:
        fields = {"token": str(self.one["app_token"]).strip(), "user": str(self.one["user_key"]).strip(), "title": self.config["title"],
                  "message": notice.text, "priority": "1" if priority(notice) == 5 else "0"}
        body, headers = multipart(fields, ("attachment", notice.picture) if notice.picture else None)
        service_post("Pushover", PUSHOVER_API, body, headers)


class GotifySender:
    """Gotify, a server of your own: POST /message with the application's token. It takes no picture."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.url = str(config["gotify"]["server"]).strip().rstrip("/") + "/message"
        self.token = str(config["gotify"]["app_token"]).strip()

    def send(self, notice: Notice) -> None:
        body = {"title": self.config["title"], "message": notice.text, "priority": priority(notice) * 2}  # Gotify's 0-10: 6, 8, 10
        service_post("Gotify", self.url, body, {"X-Gotify-Key": self.token})


class EmailSender:
    """An e-mail through the person's own mail server (SMTP), the picture attached."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.one = config["email"]

    def send(self, notice: Notice) -> None:
        one = self.one
        tls = str(one.get("tls") or "starttls")
        user = str(one.get("user") or "").strip()
        to = [address.strip() for address in str(one["to"]).split(",") if address.strip()]
        message = EmailMessage()
        message["Subject"] = "%s: %s" % (self.config["title"], " ".join(notice.text.split()))  # a header may not hold a line break
        message["From"] = user if "@" in user else to[0]
        message["To"] = ", ".join(to)
        if priority(notice) == 5:
            message["X-Priority"] = "1"
        message.set_content(notice.text)
        if notice.picture:
            message.add_attachment(notice.picture, maintype="image", subtype="jpeg", filename="printer.jpg")
        port = int(one.get("port") or {"ssl": 465, "none": 25}.get(tls, 587))
        try:
            if tls == "ssl":
                server = smtplib.SMTP_SSL(str(one["host"]).strip(), port, timeout=SERVICE_TIMEOUT_S, context=ssl.create_default_context())
            else:
                server = smtplib.SMTP(str(one["host"]).strip(), port, timeout=SERVICE_TIMEOUT_S)
            with server:
                if tls == "starttls":
                    server.starttls(context=ssl.create_default_context())
                if user:
                    server.login(user, str(one.get("password") or ""))
                server.send_message(message)
        except smtplib.SMTPResponseException as error:
            text = error.smtp_error.decode("utf-8", "replace") if isinstance(error.smtp_error, bytes) else str(error.smtp_error)
            raise SendError("the e-mail server answered %s: %s" % (error.smtp_code, text), retry=400 <= error.smtp_code < 500) from error
        except (OSError, smtplib.SMTPException) as error:
            raise SendError("the e-mail server not reachable (%s)" % error) from error
        except Exception as error:  # settings the mail library cannot use: not shown, they may hold the password
            raise SendError("e-mail: the saved settings cannot be used (%s)" % type(error).__name__, retry=False) from error


# every channel: (name, set up?, sender)
SENDERS = (("ntfy", ntfy_ready, NtfySender), ("firebase", firebase_ready, FcmSender), ("telegram", telegram_ready, TelegramSender),
           ("discord", discord_ready, DiscordSender), ("email", email_ready, EmailSender), ("pushover", pushover_ready, PushoverSender),
           ("gotify", gotify_ready, GotifySender))


def make_senders(config: Dict[str, Any]) -> List[Tuple[str, Callable[[Notice], None]]]:
    """[(channel name, send)] for every channel that is set up. A channel set up wrongly is logged and left out."""
    senders: List[Tuple[str, Callable[[Notice], None]]] = []
    for name, ready, make in SENDERS:
        if not ready(config):
            continue
        try:
            senders.append((name, make(config).send))
        except (OSError, ValueError) as error:
            LOG.error("The %s channel cannot be used: %s", name, error)
    return senders


class Channels:
    """Sends a notice through every channel that is set up. notifier.json is read again when it changes (the dashboard
    turns ntfy on or makes a new topic while the service runs). A notice already sent through a channel is not sent
    through it again when another channel fails and the outbox retries."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.path = config.get("_path")
        self.stamp = self._stamp()
        self.senders = make_senders(config)
        self._said_none = False
        self._log_channels()

    def _stamp(self) -> Any:
        try:
            info = os.stat(self.path) if self.path else None
            return (info.st_mtime, info.st_size) if info else None
        except OSError:
            return None

    def _log_channels(self) -> None:
        names = [name for name, _ in self.senders]
        LOG.info("Channels: %s", ", ".join(names) if names else "none (notifications are set up in the dashboard: Settings -> Notifications)")

    def refresh(self) -> None:
        stamp = self._stamp()
        if stamp == self.stamp or not self.path:
            return
        self.stamp = stamp
        try:
            fresh = load_config(self.path)
        except (OSError, ValueError) as error:
            LOG.error("notifier.json changed but cannot be read (%s): the channels stay as they were", error)
            return
        for key in ("ntfy", "topic", "title", "service_account_file", "project_id", "message_ttl_seconds", "fcm_url", "telegram", "discord", "email", "pushover", "gotify"):
            self.config[key] = fresh[key]
        self.senders = make_senders(self.config)
        self._said_none = False
        self._log_channels()

    def send(self, notice: Notice) -> None:
        self.refresh()
        if not self.senders:
            if not self._said_none:
                LOG.warning("No channel is set up: notifications are not sent (Settings -> Notifications in the dashboard)")
                self._said_none = True
            return
        if notice.picture is None and any(name in PICTURE_CHANNELS and name not in notice.sent_to for name, _ in self.senders):
            notice.picture = fetch_picture(self.config)  # once: a retry keeps it
        failures: List[SendError] = []
        for name, send in self.senders:
            if name in notice.sent_to:
                continue
            try:
                send(notice)
                notice.sent_to.add(name)
            except SendError as error:
                LOG.warning("%s: %s", name, error)
                failures.append(SendError("%s: %s" % (name, error), retry=error.retry))
            except Exception as error:  # 1.171.0: one channel never keeps the others from sending; its text may hold a secret
                LOG.warning("%s: failed (%s)", name, type(error).__name__)
                failures.append(SendError("%s: failed (%s)" % (name, type(error).__name__), retry=False))
        if failures:
            notice.picture = b""  # a queued notice would keep up to 8 MB for hours: the retries go without the photo
            raise SendError("; ".join(str(error) for error in failures), retry=any(error.retry for error in failures))


class Outbox:
    """Sends notices in the background, so a slow or missing internet never stops the watching; retries for a while."""

    def __init__(self, send: Callable[[Notice], None], give_up_seconds: float, dry_run: bool = False) -> None:
        self._send = send
        self.retry_first = 5.0
        self.give_up = give_up_seconds
        self.dry_run = dry_run
        self.queue: "queue.Queue[Tuple[Notice, float, float, float]]" = queue.Queue()  # (notice, created, retry not before, next delay)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="outbox", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def put(self, notice: Notice) -> None:
        LOG.info("Notification: [%s] %s", notice.kind, notice.text)
        self.queue.put((notice, time.time(), 0.0, self.retry_first))

    def _run(self) -> None:
        while not self.stop.is_set():
            try:
                notice, created, ready_at, delay = self.queue.get(timeout=0.5)
            except queue.Empty:
                continue
            wait = ready_at - time.time()
            if wait > 0:  # 1.141.0: a notice that waits for its retry steps aside, so the next one is not held by a channel that is down
                self.queue.put((notice, created, ready_at, delay))
                self.stop.wait(min(wait, 0.2))
                continue
            self._deliver(notice, created, delay)

    def _deliver(self, notice: Notice, created: float, delay: float) -> None:
        """One try: sent, or put back at the end of the queue to be tried again (5 s, 10 s ... up to 60 s) until it goes or it is too old."""
        try:
            if self.dry_run:
                LOG.info("(dry run, not sent) %s", notice.text)
            else:
                self._send(notice)
                LOG.info("Sent: %s", notice.text)
        except SendError as error:
            if not error.retry or time.time() - created > self.give_up:
                LOG.error("Notification NOT sent (%s): %s", notice.text, error)
                return
            LOG.warning("Sending failed (%s): retrying in %d s", error, delay)
            self.queue.put((notice, created, time.time() + delay, min(delay * 2, 60.0)))
        except Exception as error:  # a bug must not kill the sender
            LOG.exception("Unexpected error while sending: %s", error)


# ---------------------------------------------------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------------------------------------------------

class Worker:
    """Does the slow things (pausing, cancelling, telling the dashboard) in the background: a macro that takes a minute never stops the watching."""

    def __init__(self) -> None:
        self.queue: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="worker", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def submit(self, job: Callable[[], None]) -> None:
        self.queue.put(job)

    def _run(self) -> None:
        while not self.stop.is_set():
            try:
                job = self.queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                job()
            except Exception as error:  # a bug must not kill the worker
                LOG.exception("Unexpected error: %s", error)


class SelfWatch:
    """Tells when the program's own file has been replaced (an update): `changed()` is true once the new file is complete and valid."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.signature = self._signature()
        self.warned: Any = None

    def _signature(self) -> Optional[Tuple[int, int, int]]:
        try:
            info = os.stat(self.path)
            return (info.st_mtime_ns, info.st_size, info.st_ino)
        except OSError:
            return None

    def changed(self) -> bool:
        now = self._signature()
        if now is None or self.signature is None or now == self.signature:
            return False
        try:  # a file half written, or broken, must not stop a service that works: keep running and look again later
            with open(self.path, "r", encoding="utf-8") as handle:
                compile(handle.read(), self.path, "exec")
        except (OSError, SyntaxError, ValueError) as error:
            if self.warned != now:
                self.warned = now
                LOG.error("The file %s changed but is not valid (%s): going on with the one in use", self.path, error)
            return False
        return True


VERSION_CHECK_SECONDS = 60.0  # 1.175.0: how often KlippEye's VERSION file is read (lightness on the Pi)


# shortcut: a new release is seen by VERSION only; a dev commit without a bump leaves another printer's KlippEye on the old
# code until the next bump. Watch the git commit too if the dev channel ever ships commits without a bump.
class VersionWatch:
    """1.175.0: KlippEye's release in its VERSION file: `changed(now)` reads it at most every VERSION_CHECK_SECONDS and is true
    once it differs from the one this service started with. Another printer's KlippEye has no update entry of its own:
    an update made from the first printer's dashboard reaches it this way."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.started = self._read()
        self.next_look = 0.0

    def _read(self) -> str:
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                return handle.read().strip()
        except OSError:
            return ""  # missing for a moment while git replaces it

    def changed(self, now: float) -> bool:
        if now < self.next_look:
            return False
        self.next_look = now + VERSION_CHECK_SECONDS
        found = self._read()
        return bool(found and self.started) and found != self.started


def run(config: Dict[str, Any], dry_run: bool, stop: threading.Event, outbox_sender: Optional[Callable[[Notice], None]] = None, watch_file: Optional[str] = None,
        version_file: Optional[str] = None) -> Outbox:
    sender = outbox_sender
    if sender is None and not dry_run:
        sender = Channels(config).send
    outbox = Outbox(sender or (lambda notice: None), float(config["retry_give_up_seconds"]), dry_run)
    outbox.retry_first = float(config["retry_seconds"])
    outbox.start()
    worker = Worker()
    worker.start()
    watcher = Watcher(config)
    reader = PrinterReader(config)
    LOG.info("KlippEye notifier %s started (Moonraker %s, backend %s)%s", __version__, config["moonraker_url"], config["brain_url"], " [DRY RUN: sends nothing]" if dry_run else "")
    poll = float(config["poll_seconds"])
    heartbeat = float(config["heartbeat_seconds"])
    selfwatch = SelfWatch(watch_file) if watch_file else None
    versionwatch = VersionWatch(version_file) if version_file else None
    reported: Tuple[Any, Any] = (None, None)
    reported_at = float("-inf")

    def do(action: Action) -> None:
        if dry_run:
            LOG.info("(dry run, not done) automatic action: %s", action.kind)
            watcher.report_action(action.kind, True)
            return
        LOG.info("Automatic action: %s", action.kind)
        try:
            done = reader.act(action.kind)
        except Exception as error:  # 1.198.13: IncompleteRead, BadStatusLine...: a failure like any other, never silent
            LOG.error("Action '%s': no clear answer (%s): the print's state will tell", action.kind, error)
            done = None  # the POST may have been done: unknown, as for a timeout
        watcher.report_action(action.kind, done)

    try:
        while not stop.is_set():
            started = time.time()
            may_restart = False   # 1.175.0: only a reading that says for sure that nothing prints allows a restart
            try:
                snap = reader.snapshot(started)
                may_restart = snap.print_state is not None and snap.print_state not in ("printing", "paused")
                for notice in watcher.step(snap, started):
                    outbox.put(notice)
                for action in watcher.take_actions():
                    worker.submit(lambda action=action: do(action))
                # tell the dashboard the service is alive: when something it shows changed, and every `heartbeat` seconds
                state = (watcher.dash["stamp"], json.dumps(watcher.last_action, sort_keys=True))
                if not dry_run and (state != reported or started - reported_at >= heartbeat):
                    reported, reported_at = state, started
                    payload = {"version": __version__, "seen": int(time.time()), "applied": watcher.dash["stamp"], "lastAction": watcher.last_action}
                    worker.submit(lambda payload=payload: reader.write_status(payload))
            except Exception as error:  # keep watching whatever happens
                LOG.exception("Error while checking: %s", error)
            # 1.175.0: never while a print runs or may run (the automatic pause / cancel are done here): after it
            if may_restart and ((selfwatch is not None and selfwatch.changed()) or (versionwatch is not None and versionwatch.changed(started))):
                LOG.info("The program was updated: stopping, systemd starts the new version")
                stop.set()
            stop.wait(max(0.2, poll - (time.time() - started)))
    finally:
        outbox.stop.set()
        worker.stop.set()
    return outbox


def command_check(config: Dict[str, Any]) -> int:
    problems = 0

    def report(ok: bool, good: str, bad: str, required: bool = True) -> None:
        nonlocal problems
        print(("  OK      " if ok else ("  ERROR   " if required else "  WARNING ")) + (good if ok else bad))
        if not ok and required:
            problems += 1

    print("Checking the KlippEye notifier %s" % __version__)
    token: Optional[GoogleToken] = None
    channels = 0
    if ntfy_ready(config):
        channels += 1
        report(True, "ntfy: on (server %s, private topic set)" % config["ntfy"]["server"], "")
    elif (config.get("ntfy") or {}).get("enabled"):
        report(False, "", "ntfy is on but its topic or server is not valid: turn it on again from the dashboard (Settings -> Notifications)")
    if config["topic"] or os.path.isfile(config["service_account_file"]):
        try:
            token = GoogleToken(config["service_account_file"])
            report(True, "Firebase key found (project: %s)" % (config["project_id"] or token.project_id), "")
        except (OSError, ValueError) as error:
            report(False, "", "Firebase key not usable: %s (file: %s)" % (error, config["service_account_file"]))
        report(bool(config["topic"]), "Firebase topic set: %s" % config["topic"], "notifier.json has no \"topic\" for Firebase (it must be the same as the app's)")
        channels += 1 if token is not None and config["topic"] else 0
    for name, ready, _ in SENDERS[2:]:  # 1.171.0: the services set in the dashboard
        if ready(config):
            channels += 1
            report(True, "%s: set up" % name, "")
    if channels == 0 and problems == 0:
        report(False, "", "No notification channel is set up: turn ntfy on in the dashboard (Settings -> Notifications). The automatic pause / cancel work anyway.", required=False)
    try:
        status, info = http_json(config["moonraker_url"].rstrip("/") + "/printer/info")
        ok = status == 200 and isinstance(info, dict)
        report(ok, "Moonraker reached (Klipper: %s)" % (info.get("result") or {}).get("state") if ok else "", "Moonraker does not answer at %s (answer %s)" % (config["moonraker_url"], status))
    except OSError as error:
        report(False, "", "Moonraker not reachable at %s (%s). Check \"moonraker_url\"" % (config["moonraker_url"], error))
    try:
        status, _ = http_json(config["brain_url"].rstrip("/") + "/api/print/last_analysis", headers=backend_headers(config))
        report(status == 200, "Backend reached (AI analysis)", "The backend answers %s at %s: the AI alerts will not arrive" % (status, config["brain_url"]), required=False)
    except OSError as error:
        report(False, "", "Backend not reachable at %s (%s): the AI alerts will not arrive" % (config["brain_url"], error), required=False)
    try:
        status, answer = http_json("%s/server/database/item?namespace=%s&key=settings" % (config["moonraker_url"].rstrip("/"), DASH_NAMESPACE))
        if status == 200 and isinstance(answer, dict):
            chosen = dash_settings((answer.get("result") or {}).get("value"))
            off = sorted(name for name, value in chosen["events"].items() if not value)
            report(True, "Dashboard settings read (notifications off: %s; language: %s; automatic pause: %s; automatic cancel: %s)"
                   % (", ".join(off) or "none", chosen["language"] or "not chosen yet", "yes" if chosen["ai"]["auto_pause"] else "no", "yes" if chosen["ai"]["auto_cancel"] else "no"), "")
        elif status == 404:
            report(True, "Dashboard settings: not saved from the menu yet (notifier.json applies, automatic actions off)", "")
        else:
            report(False, "", "Moonraker's database answers %s: the choices of the dashboard menu will not arrive" % status, required=False)
    except OSError:
        pass  # Moonraker's own problem is reported above
    if ntfy_ready(config):
        server = str(config["ntfy"]["server"]).rstrip("/")
        try:
            status, _ = http_json(server + "/v1/health", timeout=10)
            report(status == 200, "ntfy server reached (%s)" % server, "The ntfy server answers %s at %s" % (status, server), required=False)
        except OSError as error:
            report(False, "", "ntfy server not reachable at %s (%s): does the Raspberry have internet?" % (server, error), required=False)
    if token is not None:
        try:
            token.get(force=True)
            report(True, "Google sign-in works (internet works and the key is valid)", "")
        except SendError as error:
            report(False, "", "Google sign-in failed: %s. Check internet and that the Raspberry's date and time are right" % error)
        except OSError as error:
            report(False, "", "Google not reachable (%s): does the Raspberry have internet?" % error)
    print("All good." if problems == 0 else "%d problem(s) to fix." % problems)
    return 0 if problems == 0 else 1


def dashboard_language(config: Dict[str, Any]) -> Optional[str]:
    """The notification language chosen in the dashboard, read once from Moonraker's database (None if not known)."""
    try:
        status, answer = http_json("%s/server/database/item?namespace=%s&key=settings" % (config["moonraker_url"].rstrip("/"), DASH_NAMESPACE))
    except OSError:
        return None
    if status == 200 and isinstance(answer, dict):
        return dash_settings((answer.get("result") or {}).get("value"))["language"]
    return None


def send_test(config: Dict[str, Any], only: Optional[str] = None) -> List[Dict[str, Any]]:
    """Sends the test notification through every channel that is set up (or the `only` one): [{"channel", "ok", "error"}]
    ([] when there is none)."""
    notice = Notice("test", message_text(config, dashboard_language(config), "test"))
    chosen = [(name, make) for name, ready, make in SENDERS if ready(config) and only in (None, name)]
    if any(name in PICTURE_CHANNELS for name, _ in chosen):
        notice.picture = fetch_picture(config)
    results = []
    for name, make in chosen:
        try:
            make(config).send(notice)
            results.append({"channel": name, "ok": True, "error": ""})
        except (OSError, ValueError, SendError) as error:
            results.append({"channel": name, "ok": False, "error": str(error)})
        except Exception as error:  # 1.171.0: the next channels are still tested; the text may hold a secret
            results.append({"channel": name, "ok": False, "error": "failed (%s)" % type(error).__name__})
    return results


def command_test(config: Dict[str, Any], as_json: bool = False, only: Optional[str] = None) -> int:
    results = send_test(config, only)
    if as_json:  # for the backend (the dashboard's "Send a test notification")
        print(json.dumps({"results": results}))
        return 0 if results and all(one["ok"] for one in results) else 1
    if not results:
        print("Test notification NOT sent: no channel is set up (turn ntfy on in the dashboard: Settings -> Notifications)")
        return 1
    for one in results:
        if one["ok"]:
            print("%s: test notification sent. It should appear on the phone within a few seconds." % one["channel"])
        else:
            print("%s: test notification NOT sent: %s" % (one["channel"], one["error"]))
    return 0 if all(one["ok"] for one in results) else 1


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="KlippEye push notifications")
    parser.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "notifier.json"))
    parser.add_argument("--check", action="store_true", help="check the configuration and the connections")
    parser.add_argument("--test", action="store_true", help="send a test notification")
    parser.add_argument("--json", action="store_true", help="with --test: print the result as JSON")
    parser.add_argument("--channel", help="with --test: only this channel (ntfy, telegram, discord, email, pushover, gotify, firebase)")
    parser.add_argument("--dry-run", action="store_true", help="watch, but print the notifications instead of sending them")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S", stream=sys.stdout)
    try:
        config = load_config(args.config, strict=bool(args.check or args.test))
    except (OSError, ValueError) as error:
        print("Cannot read %s: %s" % (args.config, error))
        return 2
    if args.check:
        return command_check(config)
    if args.test:
        return command_test(config, args.json, args.channel)
    stop = threading.Event()
    for name in ("SIGINT", "SIGTERM"):
        signal.signal(getattr(signal, name), lambda *_: stop.set())
    try:
        here = os.path.abspath(__file__)
        run(config, args.dry_run, stop, watch_file=here, version_file=os.path.join(os.path.dirname(os.path.dirname(here)), "VERSION"))
    except (OSError, ValueError) as error:
        print("Cannot start: %s" % error)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
