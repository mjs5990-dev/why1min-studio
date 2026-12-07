#!/usr/bin/env python3
"""Why1Min Studio GUI (CustomTkinter).

탭 구성
  1. 대본·연출   AI가 만든 대본/장면 JSON을 보고 고친 뒤 그대로 다시 렌더
  2. 진행 로그   지금 무엇을 하는지, 어디서 멈췄는지
  3. 업로드 문안 제목·설명·태그를 원클릭 복사
  4. 설정        API 키, 목소리, 이미지 방식, 저장 폴더

실행: 더블클릭_설치_및_실행.bat 더블클릭 (또는 python app.py)
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import traceback
import webbrowser
from pathlib import Path
from typing import Any, Dict, Optional

try:
    import customtkinter as ctk
    from tkinter import filedialog, messagebox
except Exception as e:  # pragma: no cover - GUI가 없는 환경
    raise SystemExit(
        "화면 라이브러리(customtkinter)를 불러오지 못했습니다.\n"
        f"({e})\n\n"
        "명령 창에서 아래를 실행한 뒤 다시 시작해 주세요.\n"
        "  .venv\\Scripts\\pip install customtkinter"
    )

from why1min import __version__, assets_dir, ffmpeg_util
from why1min.audio import BGM_PRESET_ORDER, BGM_PRESETS
from why1min.config import (COST_TABLE, EDGE_VOICES, IMAGE_MODELS, IMAGE_PROVIDERS,
                            KEY_LINKS, LLM_MODELS, LLM_PROVIDERS, AppConfig, config_path,
                            default_llm_model)
from why1min.pipeline import Cancelled, PipelineError, produce
from why1min.script_engine import Episode, ScriptError, generate_episode
from why1min.visuals import estimate_image_cost

APP_DIR = Path(__file__).resolve().parent
BG = "#101216"
CARD = "#1a1d24"
CARD2 = "#232833"
FG = "#eef1f7"
MUTED = "#98a2b5"
ACCENT = "#e0443c"
ACCENT_HOVER = "#c9372f"
GOLD = "#f2c14e"
GREEN = "#3fb27f"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

FONT = "Malgun Gothic"


def _open_path(path: str) -> None:
    if not path:
        return
    p = Path(path)
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(p))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)])
    except Exception:
        webbrowser.open(p.as_uri() if p.exists() else str(p))


class StudioApp(ctk.CTk):
    def __init__(self, cfg: Optional[AppConfig] = None) -> None:
        super().__init__()
        self.title(f"Why1Min Studio v{__version__} · 왜 그런지 1분 쇼츠 자동 제작")
        self.geometry("1280x920")
        self.minsize(1120, 800)
        self.configure(fg_color=BG)

        self.cfg = cfg or AppConfig.load()
        self.episode: Optional[Episode] = None
        self.result = None
        self.workdir: str = ""
        self.cancel = threading.Event()
        self.q: "queue.Queue" = queue.Queue()
        self.busy = False
        self.last_video = ""
        self.last_folder = ""
        self._log_lines = 0

        self._build()
        self.after(120, self._poll)
        self._log(f"Why1Min Studio v{__version__} 준비 완료.")
        self._check_env()

    # ------------------------------------------------------------------ 기본
    def _log(self, msg: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", str(msg) + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")
        self._log_lines += 1
        self.status.configure(text=str(msg)[:110])

    def _log_threadsafe(self, msg: str) -> None:
        self.q.put(("log", msg))

    def _progress_threadsafe(self, p: float, msg: str) -> None:
        self.q.put(("progress", (p, msg)))

    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self._log(payload)
                elif kind == "progress":
                    p, msg = payload
                    self.progress.set(max(0.0, min(1.0, p)))
                    if msg:
                        self.progress_label.configure(text=msg)
                        self.status.configure(text=msg[:110])
                elif kind == "done":
                    self._on_done(payload)
                elif kind == "error":
                    self._on_error(payload)
                elif kind == "script":
                    self._on_script(payload)
        except queue.Empty:
            pass
        self.after(120, self._poll)

    def _check_env(self) -> None:
        try:
            exe = ffmpeg_util.find_ffmpeg()
            self._log(f"ffmpeg 확인: {exe}")
        except Exception as e:  # noqa: BLE001
            self._log(f"[주의] {e}")
        if not (assets_dir() / "Pretendard-Black.otf").exists():
            self._log("[주의] 폰트 파일이 없습니다. 압축을 풀 때 assets 폴더를 함께 풀어 주세요.")

    # ------------------------------------------------------------------ 화면
    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(self, width=430, fg_color=CARD, corner_radius=0)
        left.grid(row=0, column=0, sticky="nsew")
        left.grid_propagate(False)
        self._build_left(left)

        right = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 12), pady=10)
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)
        self.tabs = ctk.CTkTabview(right, fg_color=CARD, segmented_button_selected_color=ACCENT,
                                   segmented_button_selected_hover_color=ACCENT_HOVER)
        self.tabs.grid(row=0, column=0, sticky="nsew")
        for name in ("대본·연출", "진행 로그", "업로드 문안", "설정"):
            self.tabs.add(name)
        self._build_tab_script(self.tabs.tab("대본·연출"))
        self._build_tab_log(self.tabs.tab("진행 로그"))
        self._build_tab_meta(self.tabs.tab("업로드 문안"))
        self._build_tab_settings(self.tabs.tab("설정"))

    def _build_left(self, root) -> None:
        head = ctk.CTkFrame(root, fg_color="transparent")
        head.pack(fill="x", padx=18, pady=(18, 6))
        ctk.CTkLabel(head, text="왜 그런지 1분", font=ctk.CTkFont(FONT, 26, "bold"),
                     text_color=FG).pack(anchor="w")
        ctk.CTkLabel(head, text="주제 한 줄 → 완성 쇼츠 (1080×1920)", font=ctk.CTkFont(FONT, 13),
                     text_color=MUTED).pack(anchor="w", pady=(2, 0))

        ctk.CTkLabel(root, text="① 주제", font=ctk.CTkFont(FONT, 14, "bold"),
                     text_color=GOLD).pack(anchor="w", padx=18, pady=(14, 4))
        self.topic_box = ctk.CTkTextbox(root, height=88, font=ctk.CTkFont(FONT, 15),
                                        fg_color=CARD2, wrap="word")
        self.topic_box.pack(fill="x", padx=18)
        self.topic_box.insert("1.0", "비 오는 날 유독 유난히 졸린 이유")

        ctk.CTkLabel(root, text="② 방식", font=ctk.CTkFont(FONT, 14, "bold"),
                     text_color=GOLD).pack(anchor="w", padx=18, pady=(14, 4))
        row = ctk.CTkFrame(root, fg_color="transparent")
        row.pack(fill="x", padx=18)
        self.llm_menu = ctk.CTkOptionMenu(
            row, values=[LLM_PROVIDERS[k] for k in LLM_PROVIDERS],
            command=self._on_llm_change, fg_color=CARD2, button_color=CARD2,
            font=ctk.CTkFont(FONT, 12), dropdown_font=ctk.CTkFont(FONT, 12))
        self.llm_menu.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.img_menu = ctk.CTkOptionMenu(
            row, values=[IMAGE_PROVIDERS[k] for k in IMAGE_PROVIDERS],
            command=self._on_image_change, fg_color=CARD2, button_color=CARD2,
            font=ctk.CTkFont(FONT, 12), dropdown_font=ctk.CTkFont(FONT, 12))
        self.img_menu.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.llm_menu.set(LLM_PROVIDERS.get(self.cfg.llm_provider, LLM_PROVIDERS["demo"]))
        self.img_menu.set(IMAGE_PROVIDERS.get(self.cfg.image_provider,
                                              IMAGE_PROVIDERS["sample"]))

        self.start_btn = ctk.CTkButton(root, text="▶  제작 시작", height=54,
                                       font=ctk.CTkFont(FONT, 18, "bold"),
                                       fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                       command=self._start)
        self.start_btn.pack(fill="x", padx=18, pady=(16, 6))
        row2 = ctk.CTkFrame(root, fg_color="transparent")
        row2.pack(fill="x", padx=18)
        self.script_btn = ctk.CTkButton(row2, text="대본만 만들기", height=36,
                                        fg_color=CARD2, hover_color="#2e3440",
                                        font=ctk.CTkFont(FONT, 13), command=self._script_only)
        self.script_btn.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.stop_btn = ctk.CTkButton(row2, text="■ 중지", height=36, fg_color="#3a2a2a",
                                      hover_color="#4b3434", font=ctk.CTkFont(FONT, 13),
                                      command=self._stop)
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(5, 0))

        self.progress = ctk.CTkProgressBar(root, height=10, progress_color=ACCENT,
                                           fg_color=CARD2)
        self.progress.pack(fill="x", padx=18, pady=(18, 4))
        self.progress.set(0)
        self.progress_label = ctk.CTkLabel(root, text="대기 중", font=ctk.CTkFont(FONT, 12),
                                           text_color=MUTED)
        self.progress_label.pack(anchor="w", padx=18)
        self.status = ctk.CTkLabel(root, text="", font=ctk.CTkFont(FONT, 11),
                                   text_color=MUTED, wraplength=390, justify="left")
        self.status.pack(anchor="w", padx=18, pady=(2, 10))

        ctk.CTkLabel(root, text="③ 결과", font=ctk.CTkFont(FONT, 14, "bold"),
                     text_color=GOLD).pack(anchor="w", padx=18, pady=(4, 4))
        row3 = ctk.CTkFrame(root, fg_color="transparent")
        row3.pack(fill="x", padx=18)
        ctk.CTkButton(row3, text="영상 열기", height=34, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 12),
                      command=self._open_video).pack(side="left", fill="x", expand=True, padx=(0, 5))
        ctk.CTkButton(row3, text="폴더 열기", height=34, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 12),
                      command=self._open_folder).pack(side="left", fill="x", expand=True, padx=(5, 0))

        tip = ctk.CTkLabel(
            root,
            text=("처음이라면: 대본 '데모', 이미지 '내장 샘플'로 한 편을 끝까지 만들어 보세요.\n"
                  "키 없이도 전체 과정이 돌아갑니다. 실제 업로드용은 Gemini(무료 한도) 또는 OpenAI를 권장합니다.\n"
                  "BGM과 효과음, 마지막 '구독 · 좋아요' 부탁은 기본으로 켜져 있습니다(설정 탭에서 바꿈).\n"
                  "영상은 30~45초, 세로 1080×1920, 소리는 -14 LUFS로 맞춰집니다."),
            font=ctk.CTkFont(FONT, 11), text_color=MUTED, justify="left", wraplength=390)
        tip.pack(anchor="w", padx=18, pady=(16, 8))

    def _build_tab_script(self, root) -> None:
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(root, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        ctk.CTkButton(bar, text="JSON 검증", width=110, height=32, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 12),
                      command=self._validate_json).pack(side="left", padx=(0, 6))
        ctk.CTkButton(bar, text="이 대본으로 제작", width=150, height=32, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, font=ctk.CTkFont(FONT, 12, "bold"),
                      command=self._render_edited).pack(side="left", padx=(0, 6))
        self.reimg = ctk.CTkSwitch(bar, text="이미지도 다시 만들기", font=ctk.CTkFont(FONT, 12),
                                   progress_color=ACCENT)
        self.reimg.pack(side="left", padx=(6, 12))
        ctk.CTkButton(bar, text="파일 열기", width=90, height=32, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 12),
                      command=self._load_episode_file).pack(side="right")
        ctk.CTkLabel(root, text="대사는 **강조** 표시로 노란 글씨가 됩니다. 6줄·6장면, 4번째 장면은 reveal(반전 카드), 마지막은 cta.",
                     font=ctk.CTkFont(FONT, 11), text_color=MUTED).grid(row=2, column=0, sticky="w", padx=14, pady=(2, 4))
        self.json_box = ctk.CTkTextbox(root, font=ctk.CTkFont("Consolas", 12),
                                       fg_color="#0e1116", wrap="none")
        self.json_box.grid(row=1, column=0, sticky="nsew", padx=12)

    def _build_tab_log(self, root) -> None:
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(0, weight=1)
        self.log_box = ctk.CTkTextbox(root, font=ctk.CTkFont("Consolas", 12),
                                      fg_color="#0e1116", state="disabled")
        self.log_box.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)

    def _build_tab_meta(self, root) -> None:
        root.grid_columnconfigure(0, weight=1)
        for r in range(0, 8):
            root.grid_rowconfigure(r, weight=1 if r in (3, 5) else 0)
        ctk.CTkLabel(root, text="유튜브 제목", font=ctk.CTkFont(FONT, 12, "bold"),
                     text_color=GOLD).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 2))
        self.meta_title = ctk.CTkEntry(root, font=ctk.CTkFont(FONT, 14), fg_color=CARD2)
        self.meta_title.grid(row=1, column=0, sticky="ew", padx=12)
        head = ctk.CTkFrame(root, fg_color="transparent")
        head.grid(row=2, column=0, sticky="ew", padx=12, pady=(10, 2))
        ctk.CTkLabel(head, text="설명란", font=ctk.CTkFont(FONT, 12, "bold"),
                     text_color=GOLD).pack(side="left")
        ctk.CTkButton(head, text="제목 복사", width=86, height=26, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 11),
                      command=self._copy_title).pack(side="right", padx=(6, 0))
        ctk.CTkButton(head, text="설명 복사", width=86, height=26, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 11),
                      command=self._copy_desc).pack(side="right")
        self.meta_desc = ctk.CTkTextbox(root, font=ctk.CTkFont(FONT, 12), fg_color=CARD2,
                                        wrap="word", height=150)
        self.meta_desc.grid(row=3, column=0, sticky="nsew", padx=12)
        head2 = ctk.CTkFrame(root, fg_color="transparent")
        head2.grid(row=4, column=0, sticky="ew", padx=12, pady=(10, 2))
        ctk.CTkLabel(head2, text="태그 (쉼표로 구분)", font=ctk.CTkFont(FONT, 12, "bold"),
                     text_color=GOLD).pack(side="left")
        ctk.CTkButton(head2, text="태그 복사", width=86, height=26, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 11),
                      command=self._copy_tags).pack(side="right")
        self.meta_tags = ctk.CTkTextbox(root, font=ctk.CTkFont(FONT, 12), fg_color=CARD2,
                                        wrap="word", height=70)
        self.meta_tags.grid(row=5, column=0, sticky="nsew", padx=12)
        ctk.CTkLabel(root, text="해시태그", font=ctk.CTkFont(FONT, 12, "bold"),
                     text_color=GOLD).grid(row=6, column=0, sticky="w", padx=12, pady=(10, 2))
        self.meta_hash = ctk.CTkEntry(root, font=ctk.CTkFont(FONT, 12), fg_color=CARD2)
        self.meta_hash.grid(row=7, column=0, sticky="ew", padx=12, pady=(0, 12))

    def _build_tab_settings(self, root) -> None:
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(0, weight=1)
        box = ctk.CTkScrollableFrame(root, fg_color=CARD)
        box.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        box.grid_columnconfigure(1, weight=1)

        def label(text: str, row: int, color=MUTED) -> None:
            ctk.CTkLabel(box, text=text, font=ctk.CTkFont(FONT, 12), text_color=color,
                         anchor="w").grid(row=row, column=0, sticky="w", padx=8, pady=4)

        r = 0
        ctk.CTkLabel(box, text="API 키 (내 PC의 config.json에만 저장됩니다)",
                     font=ctk.CTkFont(FONT, 13, "bold"), text_color=GOLD).grid(
            row=r, column=0, columnspan=2, sticky="w", padx=8, pady=(4, 6))
        r += 1
        label("OpenAI API 키", r)
        self.key_openai = ctk.CTkEntry(box, show="*", fg_color=CARD2,
                                       font=ctk.CTkFont(FONT, 12))
        self.key_openai.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.key_openai.insert(0, self.cfg.openai_api_key)
        r += 1
        label("Gemini API 키", r)
        self.key_gemini = ctk.CTkEntry(box, show="*", fg_color=CARD2,
                                       font=ctk.CTkFont(FONT, 12))
        self.key_gemini.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.key_gemini.insert(0, self.cfg.gemini_api_key)
        r += 1
        links = ctk.CTkFrame(box, fg_color="transparent")
        links.grid(row=r, column=0, columnspan=2, sticky="w", padx=8)
        for i, (name, url) in enumerate(KEY_LINKS):
            ctk.CTkButton(links, text=f"{name} 발급", height=26, width=150, fg_color=CARD2,
                          hover_color="#2e3440", font=ctk.CTkFont(FONT, 11),
                          command=lambda u=url: webbrowser.open(u)).pack(side="left", padx=(0, 6))
        r += 1
        label("대본 모델", r)
        self.model_menu = ctk.CTkComboBox(
            box, values=LLM_MODELS["openai"] + LLM_MODELS["gemini"],
            fg_color=CARD2, button_color=CARD2, border_color=CARD2,
            font=ctk.CTkFont(FONT, 12))
        self.model_menu.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.model_menu.set(self.cfg.llm_model or LLM_MODELS["demo"][0])
        r += 1
        ctk.CTkLabel(box, text="Gemini 대본은 gemini-3.5-flash-lite(무료 등급)를 권장합니다. "
                              "목록에 없으면 직접 입력해도 됩니다.",
                     font=ctk.CTkFont(FONT, 10), text_color=MUTED, justify="left",
                     wraplength=420).grid(row=r, column=0, columnspan=2, sticky="w",
                                          padx=8, pady=(0, 4))
        r += 1

        ctk.CTkLabel(box, text="음성", font=ctk.CTkFont(FONT, 13, "bold"),
                     text_color=GOLD).grid(row=r, column=0, columnspan=2, sticky="w",
                                           padx=8, pady=(12, 4))
        r += 1
        label("목소리", r)
        self.voice_menu = ctk.CTkOptionMenu(box, values=[v for v, _ in EDGE_VOICES],
                                            fg_color=CARD2, button_color=CARD2,
                                            font=ctk.CTkFont(FONT, 11))
        self.voice_menu.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.voice_menu.set(self.cfg.voice if self.cfg.voice in [v for v, _ in EDGE_VOICES]
                            else EDGE_VOICES[0][0])
        r += 1
        label("말 속도 (%)", r)
        self.rate_slider = ctk.CTkSlider(box, from_=0, to=40, number_of_steps=40,
                                         progress_color=ACCENT, command=self._on_rate)
        self.rate_slider.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.rate_slider.set(max(0, min(40, self.cfg.rate)))
        self.rate_label = ctk.CTkLabel(box, text=f"+{self.cfg.rate}%",
                                       font=ctk.CTkFont(FONT, 11), text_color=MUTED)
        self.rate_label.grid(row=r, column=2, padx=(0, 8))
        r += 1
        label("피치 (Hz)", r)
        self.pitch_slider = ctk.CTkSlider(box, from_=-12, to=12, number_of_steps=24,
                                          progress_color=ACCENT)
        self.pitch_slider.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.pitch_slider.set(max(-12, min(12, self.cfg.pitch_hz)))
        r += 1

        ctk.CTkLabel(box, text="이미지·화면", font=ctk.CTkFont(FONT, 13, "bold"),
                     text_color=GOLD).grid(row=r, column=0, columnspan=2, sticky="w",
                                           padx=8, pady=(12, 4))
        r += 1
        label("이미지 모델", r)
        self.image_model_menu = ctk.CTkOptionMenu(
            box, values=IMAGE_MODELS["openai"] + IMAGE_MODELS["gemini"],
            fg_color=CARD2, button_color=CARD2, font=ctk.CTkFont(FONT, 12))
        self.image_model_menu.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.image_model_menu.set(self.cfg.image_model or "gpt-image-1")
        r += 1
        label("이미지 폴더", r)
        folder_row = ctk.CTkFrame(box, fg_color="transparent")
        folder_row.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.folder_entry = ctk.CTkEntry(folder_row, fg_color=CARD2,
                                         font=ctk.CTkFont(FONT, 11))
        self.folder_entry.pack(side="left", fill="x", expand=True)
        self.folder_entry.insert(0, self.cfg.image_folder)
        ctk.CTkButton(folder_row, text="찾기", width=60, height=26, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 11),
                      command=self._pick_folder).pack(side="left", padx=(6, 0))
        r += 1
        self.fallback_switch = ctk.CTkSwitch(box, text="이미지 API 실패 시 샘플 이미지로 계속",
                                             font=ctk.CTkFont(FONT, 12), progress_color=ACCENT)
        self.fallback_switch.grid(row=r, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        if self.cfg.image_fallback:
            self.fallback_switch.select()
        r += 1
        self.sfx_switch = ctk.CTkSwitch(box, text="효과음 (whoosh·boom·ding)",
                                        font=ctk.CTkFont(FONT, 12), progress_color=ACCENT)
        self.sfx_switch.grid(row=r, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        if self.cfg.sfx_enabled:
            self.sfx_switch.select()
        r += 1
        self.bgm_switch = ctk.CTkSwitch(box, text="BGM 넣기 (말할 때 자동으로 줄임)",
                                        font=ctk.CTkFont(FONT, 12), progress_color=ACCENT)
        self.bgm_switch.grid(row=r, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        if self.cfg.bgm_enabled:
            self.bgm_switch.select()
        r += 1
        label("BGM 크기", r)
        self.bgm_gain_menu = ctk.CTkOptionMenu(
            box, values=[BGM_PRESETS[k]["label"] for k in BGM_PRESET_ORDER],
            fg_color=CARD2, button_color=CARD2, font=ctk.CTkFont(FONT, 12))
        self.bgm_gain_menu.grid(row=r, column=1, columnspan=2, sticky="ew", padx=8, pady=4)
        self.bgm_gain_menu.set(BGM_PRESETS.get(self.cfg.bgm_gain or "normal",
                                               BGM_PRESETS["normal"])["label"])
        r += 1
        label("BGM 파일", r)
        bgm_row = ctk.CTkFrame(box, fg_color="transparent")
        bgm_row.grid(row=r, column=1, columnspan=2, sticky="ew", padx=8, pady=4)
        self.bgm_entry = ctk.CTkEntry(bgm_row, fg_color=CARD2, font=ctk.CTkFont(FONT, 11),
                                      placeholder_text="비워 두면 내장 미스터리 BGM")
        self.bgm_entry.pack(side="left", fill="x", expand=True)
        self.bgm_entry.insert(0, self.cfg.bgm_file or "")
        ctk.CTkButton(bgm_row, text="찾기", width=56, height=26, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 11),
                      command=self._pick_bgm).pack(side="left", padx=(6, 0))
        ctk.CTkButton(bgm_row, text="기본", width=48, height=26, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 11),
                      command=self._clear_bgm).pack(side="left", padx=(4, 0))
        r += 1
        self.cta_switch = ctk.CTkSwitch(box, text="마지막에 '구독 · 좋아요' 부탁 넣기",
                                        font=ctk.CTkFont(FONT, 12), progress_color=ACCENT)
        self.cta_switch.grid(row=r, column=0, columnspan=2, sticky="w", padx=8, pady=(4, 4))
        if self.cfg.cta_enabled:
            self.cta_switch.select()
        r += 1

        ctk.CTkLabel(box, text="저장", font=ctk.CTkFont(FONT, 13, "bold"),
                     text_color=GOLD).grid(row=r, column=0, columnspan=2, sticky="w",
                                           padx=8, pady=(12, 4))
        r += 1
        label("결과 폴더", r)
        out_row = ctk.CTkFrame(box, fg_color="transparent")
        out_row.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        self.out_entry = ctk.CTkEntry(out_row, fg_color=CARD2, font=ctk.CTkFont(FONT, 11))
        self.out_entry.pack(side="left", fill="x", expand=True)
        self.out_entry.insert(0, self.cfg.output_dir or str(self.cfg.resolved_output_dir()))
        ctk.CTkButton(out_row, text="찾기", width=60, height=26, fg_color=CARD2,
                      hover_color="#2e3440", font=ctk.CTkFont(FONT, 11),
                      command=self._pick_out).pack(side="left", padx=(6, 0))
        r += 1
        ctk.CTkButton(box, text="설정 저장", height=38, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, font=ctk.CTkFont(FONT, 13, "bold"),
                      command=self._save_settings).grid(row=r, column=0, columnspan=2,
                                                        sticky="ew", padx=8, pady=(10, 6))
        r += 1
        cost = "\n".join(f"· {a}: {b}" for a, b in COST_TABLE)
        ctk.CTkLabel(box, text="편당 예상 비용 (참고)\n" + cost, font=ctk.CTkFont(FONT, 11),
                     text_color=MUTED, justify="left").grid(row=r, column=0, columnspan=2,
                                                            sticky="w", padx=8, pady=(6, 4))
        r += 1
        ctk.CTkLabel(box, text=f"설정 파일: {config_path()}", font=ctk.CTkFont(FONT, 10),
                     text_color=MUTED).grid(row=r, column=0, columnspan=2, sticky="w",
                                            padx=8, pady=(0, 10))

    # ------------------------------------------------------------------ 이벤트
    def _on_llm_change(self, label: str) -> None:
        for k, v in LLM_PROVIDERS.items():
            if v == label:
                self.cfg.llm_provider = k
                models = LLM_MODELS.get(k) or ["demo-writer"]
                self.cfg.llm_model = models[0]
                if hasattr(self, "model_menu"):
                    self.model_menu.set(models[0])
                break

    def _on_image_change(self, label: str) -> None:
        for k, v in IMAGE_PROVIDERS.items():
            if v == label:
                self.cfg.image_provider = k
                if k in IMAGE_MODELS:
                    self.cfg.image_model = IMAGE_MODELS[k][0]
                break

    def _on_rate(self, value: float) -> None:
        self.rate_label.configure(text=f"+{int(value)}%")

    def _pick_folder(self) -> None:
        p = filedialog.askdirectory(title="이미지가 들어 있는 폴더")
        if p:
            self.folder_entry.delete(0, "end")
            self.folder_entry.insert(0, p)
            self.cfg.image_folder = p
            self.img_menu.set(IMAGE_PROVIDERS["folder"])
            self.cfg.image_provider = "folder"

    def _pick_bgm(self) -> None:
        p = filedialog.askopenfilename(
            title="BGM 으로 쓸 MP3/WAV 파일",
            filetypes=[("음악 파일", "*.mp3 *.wav *.m4a *.aac *.ogg *.flac"), ("모든 파일", "*.*")])
        if p:
            self.bgm_entry.delete(0, "end")
            self.bgm_entry.insert(0, p)
            self.bgm_switch.select()

    def _clear_bgm(self) -> None:
        self.bgm_entry.delete(0, "end")

    def _pick_out(self) -> None:
        p = filedialog.askdirectory(title="결과를 저장할 폴더")
        if p:
            self.out_entry.delete(0, "end")
            self.out_entry.insert(0, p)

    def _collect(self) -> AppConfig:
        c = self.cfg
        c.openai_api_key = self.key_openai.get().strip()
        c.gemini_api_key = self.key_gemini.get().strip()
        model = self.model_menu.get().strip()
        # 고른 대본 제공자와 모델 이름이 어긋나지 않게 맞춘다
        # (CTkComboBox 라서 직접 입력한 값도 그대로 살린다)
        if not model:
            model = default_llm_model(c.llm_provider)
        elif c.llm_provider == "gemini" and not model.startswith("gemini"):
            model = default_llm_model("gemini")
        elif c.llm_provider == "openai" and not model.startswith(("gpt", "o1", "o3", "o4")):
            model = default_llm_model("openai")
        c.llm_model = model
        c.voice = self.voice_menu.get()
        c.rate = int(self.rate_slider.get())
        c.pitch_hz = int(self.pitch_slider.get())
        c.image_model = self.image_model_menu.get().strip()
        c.image_folder = self.folder_entry.get().strip()
        c.image_fallback = bool(self.fallback_switch.get())
        c.sfx_enabled = bool(self.sfx_switch.get())
        c.bgm_enabled = bool(self.bgm_switch.get())
        label = self.bgm_gain_menu.get()
        c.bgm_gain = next((k for k in BGM_PRESET_ORDER if BGM_PRESETS[k]["label"] == label),
                          "normal")
        c.bgm_file = self.bgm_entry.get().strip()
        c.cta_enabled = bool(self.cta_switch.get())
        c.output_dir = self.out_entry.get().strip()
        return c

    def _save_settings(self) -> None:
        self._collect()
        try:
            path = self.cfg.save()
            self._log(f"설정을 저장했습니다: {path}")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("설정 저장 실패", str(e))

    def _topic(self) -> str:
        return self.topic_box.get("1.0", "end").strip()

    # ------------------------------------------------------------------ 작업
    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.start_btn, self.script_btn):
            b.configure(state=state)

    def _start(self) -> None:
        topic = self._topic()
        if len(topic) < 2:
            messagebox.showinfo("주제", "주제를 한 줄로 입력해 주세요.")
            return
        if self.busy:
            return
        cfg = self._collect()
        self.cancel.clear()
        self.progress.set(0)
        self.progress_label.configure(text="시작...")
        self._set_busy(True)
        self._log("=" * 50)
        self._log(f"제작 시작 · {topic}")

        def work() -> None:
            try:
                res = produce(topic, cfg, log=self._log_threadsafe,
                              progress=self._progress_threadsafe,
                              cancel_event=self.cancel)
                self.q.put(("done", res))
            except Cancelled as e:
                self.q.put(("error", ("중지", str(e))))
            except (PipelineError, ScriptError) as e:
                self.q.put(("error", ("작업 실패", str(e))))
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", ("예상하지 못한 오류", f"{e}\n\n{traceback.format_exc()[-1200:]}")))

        threading.Thread(target=work, daemon=True).start()

    def _script_only(self) -> None:
        topic = self._topic()
        if len(topic) < 2:
            messagebox.showinfo("주제", "주제를 한 줄로 입력해 주세요.")
            return
        if self.busy:
            return
        cfg = self._collect()
        self.cancel.clear()
        self._set_busy(True)
        self._log(f"대본만 만들기 · {topic}")

        def work() -> None:
            try:
                ep = generate_episode(topic, cfg, log=self._log_threadsafe)
                self.q.put(("script", ep))
            except (ScriptError, Exception) as e:  # noqa: BLE001
                self.q.put(("error", ("대본 실패", str(e))))

        threading.Thread(target=work, daemon=True).start()

    def _stop(self) -> None:
        if self.busy:
            self.cancel.set()
            self._log("중지 요청... 현재 프레임에서 멈춥니다.")

    # ------------------------------------------------------------------ 완료 처리
    def _on_script(self, ep: Episode) -> None:
        self._set_busy(False)
        self.episode = ep
        self._show_episode(ep)
        self._log(f"대본 완성 · {len(ep.lines)}줄 · 예상 {ep.seconds_estimate(self.cfg.rate):.0f}초")
        self.progress_label.configure(text="대본 준비 완료")
        self.progress.set(0.3)
        self.tabs.set("대본·연출")

    def _on_done(self, res) -> None:
        self._set_busy(False)
        self.result = res
        self.last_video = res.video_path
        self.last_folder = res.workdir
        self.progress.set(1.0)
        self.progress_label.configure(text="완성!")
        self._log("완료: " + res.video_path)
        if res.note:
            self._log("참고: " + res.note)
        ep_path = res.episode_path or str(Path(res.workdir) / "episode.json")
        try:
            ep = Episode.load(ep_path)
            self.episode = ep
            self._show_episode(ep)
            self.workdir = res.workdir
        except Exception as e:  # noqa: BLE001
            self._log(f"[주의] 대본을 다시 읽지 못했습니다: {e}")
        self.tabs.set("업로드 문안")

    def _on_error(self, payload) -> None:
        self._set_busy(False)
        title, msg = payload
        self._log(f"[{title}] {msg}")
        self.progress_label.configure(text=title)
        messagebox.showerror(title, str(msg)[:1800])

    def _show_episode(self, ep: Episode) -> None:
        data = ep.to_dict()
        self.json_box.delete("1.0", "end")
        self.json_box.insert("1.0", json.dumps(data, ensure_ascii=False, indent=2))
        yt = ep.youtube or {}
        self.meta_title.delete(0, "end")
        self.meta_title.insert(0, yt.get("title") or ep.title)
        self.meta_desc.delete("1.0", "end")
        self.meta_desc.insert("1.0", yt.get("description") or "")
        self.meta_tags.delete("1.0", "end")
        self.meta_tags.insert("1.0", ", ".join(str(t).lstrip("#") for t in (yt.get("tags") or [])))
        self.meta_hash.delete(0, "end")
        self.meta_hash.insert(0, " ".join(h if str(h).startswith("#") else "#" + str(h)
                                         for h in (yt.get("hashtags") or [])))

    def _validate_json(self) -> None:
        try:
            data = json.loads(self.json_box.get("1.0", "end"))
            ep = Episode.from_dict(data)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("JSON 검증", f"문제가 있습니다:\n{e}")
            self._log(f"JSON 검증 실패: {e}")
            return
        self.episode = ep
        self._show_episode(ep)
        self._log(f"JSON 정상 · {len(ep.lines)}줄 / {len(ep.scenes)}장면 · 예상 {ep.seconds_estimate(self.cfg.rate):.0f}초")
        messagebox.showinfo("JSON 검증", f"정상입니다.\n{len(ep.lines)}줄 · {len(ep.scenes)}장면\n"
                                       f"예상 길이 {ep.seconds_estimate(self.cfg.rate):.0f}초")

    def _render_edited(self) -> None:
        if self.busy:
            return
        try:
            data = json.loads(self.json_box.get("1.0", "end"))
            ep = Episode.from_dict(data)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("대본 오류", f"JSON을 먼저 고쳐 주세요:\n{e}")
            return
        cfg = self._collect()
        regenerate = bool(self.reimg.get())
        if regenerate:
            ep.images = {}
        self.cancel.clear()
        self._set_busy(True)
        self._log("고친 대본으로 렌더를 다시 시작합니다...")
        work = self.workdir or ""

        def run() -> None:
            try:
                res = produce(ep.topic or self._topic(), cfg, log=self._log_threadsafe,
                              progress=self._progress_threadsafe, cancel_event=self.cancel,
                              draft=ep, workdir=work or None,
                              reuse_images=not regenerate)
                self.q.put(("done", res))
            except Cancelled as e:
                self.q.put(("error", ("중지", str(e))))
            except (PipelineError, ScriptError) as e:
                self.q.put(("error", ("렌더 실패", str(e))))
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", ("예상하지 못한 오류", f"{e}\n{traceback.format_exc()[-1200:]}")))

        threading.Thread(target=run, daemon=True).start()

    def _load_episode_file(self) -> None:
        p = filedialog.askopenfilename(title="episode.json 열기",
                                       filetypes=[("JSON", "*.json"), ("모든 파일", "*.*")])
        if not p:
            return
        try:
            ep = Episode.load(p)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("대본 열기", str(e))
            return
        self.episode = ep
        self._show_episode(ep)
        self._log(f"대본을 열었습니다: {p}")
        if ep.images:
            self.workdir = str(Path(list(ep.images.values())[0]).parent.parent)

    # ------------------------------------------------------------------ 복사/열기
    def _copy(self, text: str, what: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text or "")
        self._log(f"{what}을(를) 클립보드에 복사했습니다.")

    def _copy_title(self) -> None:
        self._copy(self.meta_title.get(), "제목")

    def _copy_desc(self) -> None:
        self._copy(self.meta_desc.get("1.0", "end").strip(), "설명란")

    def _copy_tags(self) -> None:
        tags = self.meta_tags.get("1.0", "end").strip().replace("\n", " ")
        hs = self.meta_hash.get().strip()
        self._copy((tags + ("\n" + hs if hs else "")).strip(), "태그")

    def _open_video(self) -> None:
        if self.last_video and Path(self.last_video).exists():
            _open_path(self.last_video)
        else:
            messagebox.showinfo("영상", "아직 만든 영상이 없습니다.")

    def _open_folder(self) -> None:
        if self.last_video and Path(self.last_video).exists():
            _open_path(str(Path(self.last_video).parent))
        else:
            _open_path(str(self.cfg.resolved_output_dir()))


def main() -> None:
    app = StudioApp(AppConfig.load())
    app.mainloop()


if __name__ == "__main__":
    main()
