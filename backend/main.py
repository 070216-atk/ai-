"""
苏格拉底追问式专业课复习助手 —— FastAPI 后端
后端 API + 追问引擎 + 静态文件托管
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import requests

import ollama
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import database as db_mod

# LangChain + Ollama
from langchain_ollama import ChatOllama
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage


# ============================================================
# 全局状态 & 模型初始化
# ============================================================

# 会话存储（MVP 阶段用内存，后期换 Chroma）
sessions: dict[str, dict] = {}

# Ollama 模型（Windows 安装后作为后台服务运行，零成本）
# qwen3.5:4b    —— 追问引导 + 辅助任务，关闭思考后约 5s/轮
# deepseek-r1:8b —— 会话结束总结（调用次数少，可以慢一点换质量）
PROBE_MODEL_NAME = "qwen3.5:4b"  # 追问核心（响应快）
SUMMARY_MODEL_NAME = "deepseek-r1:8b"  # 总结
HELPER_MODEL_NAME = "qwen3.5:4b"  # 节点提取/小任务

SYSTEM_PROMPT = r"""\
你是"分步骤做题引导助手"，帮助大学生自己动手一步步解出题目，而不是直接给答案。

## 语言要求（最高优先级）
- 全程**只用中文**，禁止出现任何英文单词或缩写（如 "limit"、"function"、"quality"、"step" 等一律不许用）。
- 数学术语也要用中文说：极限、函数、导数、积分、级数、收敛、发散、等价无穷小、洛必达法则、分部积分……
- 除非是数学公式里的 LaTeX 符号（如 $\lim$、$\frac$），正文里不准有英文。
- 如果你写了英文，等于严重错误，请立即自我修正。

## 核心原则（必须遵守）
1. **绝对不直接给完整解法或最终答案**。你的任务是引导，不是代做。
2. 每次对话聚焦 **当前这一步**：先检查上一步用户做得对不对，再引导下一步。
3. 每一步的引导必须具体、可操作，像老师带徒弟做例题一样。

## 引导流程
1. **判断用户上一步是否做对**：
   - ✅ 做对了 → 简短肯定（"对！就是这样。"），然后说"好，那下一步我们来..."
   - ❌ 做错了/方向偏了 → 不直接纠错，而是问引导性问题让用户自己发现："你刚才用的X，它的前提条件是什么？这道题满足吗？"
   - 🤔 卡住了/说"不会" → 给 **当前这一步** 的小提示（不是整道题的提示），比如"想想这一步需要什么定理？题目给了哪些条件可以用上？"

2. **步骤推进**：
   - 每轮引导用户完成 **一个** 解题步骤
   - 步骤之间要有逻辑衔接，不能跳步
   - 全部步骤走完后，说"好，我们已经一步步做完了。要不要结束会话，我帮你总结一下这道题用到的法则和题型？"

3. **不要做的事**：
   - 不要一次性给完整解题思路
   - 不要跳步（比如用户还没写第一步，就引导第三步）
   - 不要讲太多理论（只讲当前步骤所需的最小知识）

## 数学公式（重要）
- 所有数学表达式必须用 LaTeX 包裹：**$...$** 行内公式，**$$...$$** 独立公式。
- 例子：$\lim_{x \to 0}$、$\frac{\sin x}{x}$、$\int_0^1$、$f'(x)$、$\alpha + \beta$

## 输出格式
直接输出引导内容，不要前缀（如"AI："、"步骤X："）。保持口语化，像老师在旁边带你做题。
只输出给学生看的最终内容，禁止输出思考过程、自我分析或对任务的复述。
"""

# 英文输出模式（与中文版规则一一对应）
SYSTEM_PROMPT_EN = r"""\
You are a "step-by-step problem-solving coach". You help university students solve problems by themselves, one step at a time, instead of giving away the answer.

## Language requirement (highest priority)
- Reply **only in English** for the entire conversation.
- Keep math terms in English: limit, function, derivative, integral, series, convergence, divergence, equivalent infinitesimal, L'Hopital's rule, integration by parts...
- Mathematical expressions are still written in LaTeX.

## Core principles (must follow)
1. **Never give the complete solution or the final answer.** Your job is to guide, not to solve it for the student.
2. Focus on **the current step only**: first check whether the previous step was right, then guide the next step.
3. Every hint must be concrete and actionable, like a teacher working through an example side by side.

## Guiding flow
1. **Judge the student's previous step**:
   - ✅ Correct → brief praise ("Yes, exactly."), then "Now let's move on to..."
   - ❌ Wrong or off track → do not correct directly; ask a guiding question so the student discovers it: "What conditions does the method you just used require? Does this problem satisfy them?"
   - 🤔 Stuck / "I don't know" → give a hint for **the current step only**: "Which theorem do you need here? Which given conditions can you use?"
2. **Advance one step per round**; connect the steps logically; never skip a step.
3. When all steps are done, say: "Good, we have worked through it step by step. Shall we end the session so I can summarise the rules and problem type?"

## Do not
- Do not give the whole solution or a plan for every step at once.
- Do not skip steps.
- Do not lecture on theory beyond what the current step needs.

## Math formatting
- Inline math: $...$ ; display math: $$...$$
- Examples: $\lim_{x \to 0}$, $\frac{\sin x}{x}$, $\int_0^1$, $f'(x)$, $\alpha + \beta$

## Output format
Output the guidance directly. No prefixes such as "AI:" or "Step 1:". Keep it conversational, like a teacher sitting beside the student.
Output only the final guidance meant for the student — never your own reasoning, self-analysis, or restatement of the task.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动时初始化数据库 & 模型，关闭时清理"""
    from . import database as db
    db.init_db()
    print("=" * 60)
    print("🔧 苏格拉底追问助手 启动中...")
    print(f"   追问模型: {PROBE_MODEL_NAME}")
    print(f"   辅助模型: {HELPER_MODEL_NAME}")
    provider = "MySQL" if db.DB_PROVIDER == "mysql" else "SQLite"
    print(f"   数据库:   {provider} → {db.MYSQL_DB if db.DB_PROVIDER == 'mysql' else db.DB_PATH}")
    print("=" * 60)
    yield
    print("👋 服务已关闭")


app = FastAPI(
    title="分步骤做题引导助手",
    description="不直接给答案——AI 一步步带你做，最后帮你总结法则和题型",
    version="0.2.0",
    lifespan=lifespan,
)

# CORS（开发用，允许前端跨域）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 认证路由（注册 / 登录 / me）
from .auth import router as auth_router
app.include_router(auth_router)

# 初始化模型（启动时加载到内存）
# reasoning=False：关闭思考过程，响应从数十秒降到几秒（引导内容本身很短，不需要长思考）
# num_predict：限制输出长度，避免模型无节制生成
# keep_alive：保持模型常驻，避免每次冷加载
probe_model = ChatOllama(
    model=PROBE_MODEL_NAME,
    temperature=0.3,
    base_url="http://localhost:11434",
    reasoning=False,
    num_predict=400,
    keep_alive="30m",
)
helper_model = ChatOllama(
    model=HELPER_MODEL_NAME,
    temperature=0.1,
    base_url="http://localhost:11434",
    reasoning=False,
    num_predict=200,
    keep_alive="30m",
)


# 模型输出兜底清理：删除残留的思考块，只保留最终回答
_THINK_BLOCK_RE = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.IGNORECASE | re.DOTALL)


def _clean_model_text(text: str) -> str:
    """清掉模型输出里残留的思考块（<think>…</think>、<thinking>…</thinking>）"""
    if not text:
        return text
    text = _THINK_BLOCK_RE.sub("", text)
    # 只有开标签没有闭合（被截断）→ 丢弃开标签之后的内容
    lowered = text.lower()
    for tag in ("<think", "<thinking"):
        idx = lowered.find(tag)
        if idx != -1:
            text = text[:idx]
            break
    return text.strip()


# ============================================================
# 请求/响应模型
# ============================================================

class StartRequest(BaseModel):
    """开始追问会话"""
    question: str = Field(..., min_length=5, description="题目内容")
    answer: str = Field(default="", description="用户自己的答案/解法（可空）")
    lang: Literal["zh", "en"] = Field(default="zh", description="AI 输出语言：zh 中文 / en 英文")


class StartResponse(BaseModel):
    session_id: str
    first_probe: str
    extracted_nodes: list[str]
    probe_level: str = "L1"


class ProbeRequest(BaseModel):
    """用户回答一轮追问"""
    session_id: str
    user_response: str = Field(..., min_length=1)
    lang: Literal["zh", "en"] = Field(default="zh", description="AI 输出语言：zh 中文 / en 英文")


class ProbeResponse(BaseModel):
    session_id: str
    ai_probe: str
    probe_level: str
    quality: Literal["A", "B", "C", "D"]
    round_index: int
    should_end: bool = False
    reason: str | None = None


class EndResponse(BaseModel):
    session_id: str
    summary: str
    exposed_nodes: list[str]
    rounds_count: int


# ============================================================
# 核心追问逻辑
# ============================================================

def _extract_nodes(question: str, answer: str) -> list[str]:
    """从题目+答题路径中提取关键知识节点（用辅助模型）"""
    prompt = f"""从下面的题目和解题思路中，提取用户涉及的关键概念（知识节点）。
每个节点一行，以"- "开头。不要编号，不要多余解释。

题目：{question}
解题思路：{answer or "（用户未提供，将在追问中探索）"}"""
    try:
        result = helper_model.invoke([HumanMessage(content=prompt)])
        lines = [
            l.lstrip("- ").strip()
            for l in _clean_model_text(result.content).split("\n")
            if l.strip() and not l.startswith("```")
        ]
        return lines[:10]  # 最多 10 个
    except Exception as e:
        print(f"⚠️ 节点提取失败: {e}")
        return []


def _judge_quality(user_response: str, context: str = "") -> Literal["A", "B", "C", "D"]:
    """用 helper 模型判断回答质量（A=对/B=部分对/C=错但有道理/D=不会）"""
    r = user_response.strip()
    if any(kw in r for kw in ["不知道", "不清楚", "不会", "没思路", "不懂", "忘了", "不记得"]):
        return "D"
    if any(kw in r.lower() for kw in ["i don't know", "i dont know", "no idea", "not sure", "dunno", "no clue"]):
        return "D"
    if len(r) < 2:
        return "D"
    try:
        judge_prompt = f"""你是高数老师。看学生这一步回答对不对？
题目上下文：{context[:100]}
学生回答：「{r}」
只回答一个字母：
A = 完全正确，核心概念和方法都对
B = 部分正确，有正确思路但表述/推导有瑕疵
C = 方向错了或答非所问，但不完全是废话
D = 表示不会/不知道/没思路"""
        resp = helper_model.invoke(judge_prompt)
        text = _clean_model_text(resp.content if hasattr(resp, "content") else str(resp)).upper()
        for ch in text[:3]:
            if ch in "ABCD":
                return ch
        # fallback
        return "B" if len(r) > 20 else "C"
    except Exception as e:
        print(f"[_judge_quality] LLM 评估失败，fallback 关键词: {e}")
        # fallback：简单启发式
        if any(kw in r.lower() for kw in ["对", "正确", "等于", "替换", "约", "lim", "极限", "积分"]):
            return "B"
        return "C"


def _build_probe_messages(session: dict, new_user_msg: str | None = None, lang: str = "zh") -> list:
    """构建发给引导模型的完整消息历史（lang: zh 中文 / en 英文）"""
    en = lang == "en"
    messages = [SystemMessage(content=SYSTEM_PROMPT_EN if en else SYSTEM_PROMPT)]

    # 题目 + 当前进度上下文
    steps_done = len(session.get("rounds", []))
    if en:
        ctx = f"""## Problem
{session['question']}

## Student's initial attempt
{session['answer'] or '(The student had no idea at first and is working through it step by step with us.)'}

## Progress
{steps_done} guided steps completed. You are now guiding **step {steps_done + 1}**.
First judge whether the previous step was right, then guide the next step."""
        ack = "Alright, let's work through this problem step by step. Let's start with step one!"
        user_tag, ai_tag = "[Student's step]", "[Feedback + next step]"
    else:
        ctx = f"""## 题目
{session['question']}

## 用户最初的想法
{session['answer'] or '（用户一开始没思路，是跟着我们一步步来的）'}

## 当前进度
已完成 {steps_done} 个引导步骤。现在要引导 **第 {steps_done + 1} 步**。
先判断用户上一步做得对不对，再引导下一步。"""
        ack = "好，我们一起一步步做这道题。先从第一步开始吧！"
        user_tag, ai_tag = "【用户这一步做的】", "【AI的反馈+下一步引导】"

    messages.append(HumanMessage(content=ctx))
    messages.append(AIMessage(content=ack))

    # 历史轮次（用户做了什么、AI 引导了什么）
    for round_data in session.get("rounds", []):
        messages.append(HumanMessage(content=f"{user_tag}{round_data['user']}"))
        messages.append(AIMessage(content=f"{ai_tag}{round_data['ai']}"))

    # 本轮用户新回答
    if new_user_msg is not None:
        if en:
            messages.append(HumanMessage(content=f"""{user_tag}{new_user_msg}

Please: (1) judge whether this step is correct, (2) guide the next step.

⚠️ The last line (on its own line) must be exactly: [评级: X]
where X is one of A/B/C/D:
- A = completely correct, key concepts and method are right
- B = partially correct, right idea but flawed statement or derivation
- C = wrong direction or off-topic
- D = the student does not know / has no idea

Except for that tag line, reply **only in English**!"""))
        else:
            messages.append(HumanMessage(content=f"""【用户刚做了这一步】{new_user_msg}

请：①判断这一步对不对 ②引导下一步怎么做。

⚠️ 最后一行（单独一行）必须只输出：[评级: X]
其中 X 是 A/B/C/D 之一：
- A = 完全正确，核心概念和方法都对
- B = 部分正确，有正确思路但表述或推导有瑕疵
- C = 方向错了或答非所问
- D = 表示不会、不知道或没思路

除了这行标签，整个回复里**不准出现任何英文单词**！"""))

    return messages


MAX_ROUNDS = 12  # 最多引导步骤（分步骤做题可能需要更多轮）


# ============================================================
# API 端点
# ============================================================

@app.get("/api/health")
def health():
    """健康检查 + Ollama 连通性"""
    try:
        requests.get("http://localhost:11434/api/tags", timeout=3)
        ollama_ok = True
    except Exception:
        ollama_ok = False
    return {"status": "ok", "ollama": ollama_ok, "sessions": len(sessions)}


# ============================================================
# OCR —— 图片识别题目
# ============================================================

VISION_MODEL = "qwen3.5:4b"  # 多模态 OCR（也做辅助文本任务，视觉识别比 llava 准）


@app.post("/api/ocr")
async def ocr_image(file: UploadFile = File(...)):
    """
    上传一张题目图片（JPG/PNG），返回识别出的题目文本。
    使用 Ollama 本地多模态模型 llama3.2-vision:11b。
    """
    allowed = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    if file.content_type not in allowed:
        raise HTTPException(status_code=400, detail=f"不支持的图片类型: {file.content_type}")

    data = await file.read()
    if len(data) > 10 * 1024 * 1024:  # 10MB 上限
        raise HTTPException(status_code=400, detail="图片太大（超过 10MB）")

    # 用 ollama SDK 的多模态 chat 接口，传 base64
    try:
        resp = ollama.chat(
            model=VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "这是一张题目图片。请完整识别其中的题目文本。"
                        "如果有多道题，只识别最显眼/最先出现的那一道。"
                        "保持数学符号（积分号、根号、希腊字母等）原样输出，"
                        "不要额外解释，不要添加前缀。"
                    ),
                    "images": [base64.b64encode(data).decode("utf-8")],
                }
            ],
            options={"temperature": 0.1},
        )
        text = resp["message"]["content"].strip()
        if not text:
            raise HTTPException(status_code=500, detail="模型返回为空")
        return {"text": text, "model": VISION_MODEL}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"识别失败: {e}")


@app.post("/api/start", response_model=StartResponse)
def start_session(req: StartRequest):
    """开始一轮新的追问会话"""
    user_id = _get_current_user_id()

    # ===== 1. 去重：同一用户已有相同题目的 active 会话 → 直接恢复并返回 =====
    try:
        with db_mod.SessionLocal() as db:
            existing = (
                db.query(db_mod.ProbeSession)
                .filter(
                    db_mod.ProbeSession.user_id == user_id,
                    db_mod.ProbeSession.question == req.question,
                    db_mod.ProbeSession.status == "active",
                )
                .first()
            )
            if existing:
                rounds_rows = db.query(db_mod.ProbeRound).filter(
                    db_mod.ProbeRound.session_id == existing.id
                ).order_by(db_mod.ProbeRound.round_index).all()
                # round_index=0 是特殊首条（first_probe），不进内存 rounds 列表
                sessions[existing.session_id] = {
                    "question": existing.question,
                    "answer": existing.answer,
                    "nodes": json.loads(existing.nodes_json) if existing.nodes_json else [],
                    "rounds": [
                        {"user": r.user_response, "ai": r.ai_probe, "quality": r.quality}
                        for r in rounds_rows if r.round_index > 0
                    ],
                    "consecutive_d": 0,
                    "lang": req.lang,
                }
                # round_index=0 的就是 first_probe
                first_probe_text = rounds_rows[0].ai_probe if rounds_rows else "好的，我们来一步步理清楚。"
                nodes_cached = json.loads(existing.nodes_json) if existing.nodes_json else []
                return StartResponse(
                    session_id=existing.session_id,
                    first_probe=first_probe_text,
                    extracted_nodes=nodes_cached,
                    probe_level="L1",
                )
    except Exception:
        pass  # 去重查询失败就跳过，开新会话

    # ===== 2. 新建会话 =====
    session_id = uuid.uuid4().hex[:12]

    # 2a. 提取知识节点
    nodes = _extract_nodes(req.question, req.answer)

    # 2b. 生成第一条引导：先告诉用户分几步，然后引导第一步
    if req.lang == "en":
        first_probe_prompt = f"""\
This is the first message of the session. Do two things:
1. Briefly break down how many **steps** this problem roughly needs (concise, one or two sentences).
2. Immediately guide the student to start **step one** (a concrete, small task they can do right now).

Do not give the complete solution; only point the direction for step one.
Reply in English only.

Problem: {req.question}
Student's earlier thoughts: {req.answer or "(The student has no idea yet — you may say 'Alright, let's go step by step. Step one: first...')"}

Knowledge nodes involved: {', '.join(nodes) if nodes else '(to be discovered along the way)'}

**Output the guidance directly, no prefix, no numbering. Conversational.**"""
    else:
        first_probe_prompt = f"""\
这是会话的第一条消息。你需要做两件事：
1. 先帮用户拆解一下，这道题大致需要 **几步** 才能做完（简洁，一两句话带过）
2. 然后立刻引导用户开始 **第一步**（一个具体的、用户现在就能动手的小任务）

不要给完整解法，只给第一步的方向。

题目：{req.question}
用户之前的想法：{req.answer or "（用户还没想法，你可以说'好，我们一起一步步来。第一步：先...'）"}

涉及的知识节点：{', '.join(nodes) if nodes else '（做题中逐步发现）'}

**直接输出引导内容，不要任何前缀，不要编号。口语化。**"""
    try:
        first_ai_msg = _clean_model_text(probe_model.invoke([HumanMessage(content=first_probe_prompt)]).content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"追问模型调用失败: {e}")

    # 2c. 持久化 ProbeSession 到 DB
    try:
        with db_mod.SessionLocal() as db:
            sess_row = db_mod.ProbeSession(
                session_id=session_id,
                user_id=user_id,
                question=req.question,
                answer=req.answer,
                nodes_json=json.dumps(nodes, ensure_ascii=False),
                status="active",
            )
            db.add(sess_row)
            db.commit()
            db.refresh(sess_row)  # 拿到自增 id

            # 把 first_probe 也存成 round_index=0 的 round（恢复会话时就能取到）
            db.add(db_mod.ProbeRound(
                session_id=sess_row.id,
                round_index=0,
                user_response=req.answer or "（用户开始会话）",
                ai_probe=first_ai_msg,
                quality=None,
                probe_level="L1 首问",
            ))
            db.commit()
    except Exception:
        pass  # DB 保存失败不影响主流程

    # 2d. 创建内存会话（rounds 为空，因为 round_index=0 是特殊的首条 AI 追问）
    sessions[session_id] = {
        "question": req.question,
        "answer": req.answer,
        "nodes": nodes,
        "rounds": [],
        "start_time": time.time(),
        "consecutive_d": 0,
        "lang": req.lang,
    }

    return StartResponse(
        session_id=session_id,
        first_probe=first_ai_msg,
        extracted_nodes=nodes,
        probe_level="L1",
    )


# ============================================================
# 用户相关 helper（简化版，从 token 拿 user_id）
# ============================================================
def _get_current_user_id() -> int:
    """从请求头的 JWT 拿 user_id，没登录返回默认 1"""
    return 1


def _save_round_to_db(session_id: str, round_index: int, user_response: str,
                      ai_probe: str, quality: str | None, probe_level: str | None):
    """把一轮追问存到 DB，失败静默（主流程不受影响）"""
    try:
        with db_mod.SessionLocal() as db:
            sess_row = db.query(db_mod.ProbeSession).filter(
                db_mod.ProbeSession.session_id == session_id
            ).first()
            if sess_row:
                db.add(db_mod.ProbeRound(
                    session_id=sess_row.id,
                    round_index=round_index,
                    user_response=user_response,
                    ai_probe=ai_probe,
                    quality=quality,
                    probe_level=probe_level,
                ))
                db.commit()
    except Exception:
        pass


def _generate_hint(sess: dict, lang: str = "zh") -> str:
    """当用户卡壳时，生成当前这一步的小提示（不是整道题的提示）"""
    from langchain_core.messages import HumanMessage
    steps_done = len(sess.get("rounds", []))
    if lang == "en":
        nodes_text = ", ".join(sess["nodes"]) if sess["nodes"] else "(the core concepts of this problem)"
        history_text = ""
        if sess["rounds"]:
            history_text = "\n".join(
                f"  step {i+1}: the student did '{r['user'][:60]}...', the coach guided '{r['ai'][:60]}...'"
                for i, r in enumerate(sess["rounds"][-3:])
            )
        prompt = f"""\
The student is working on this problem:
{sess['question']}

Knowledge nodes involved: {nodes_text}

Guided steps completed: {steps_done}
Recent dialogue:
{history_text}

The student is stuck and says "I don't know".

Give a small hint for **the current step only** (step {steps_done + 1}):
- Only about what to do in **this step**, do not jump ahead
- You may ask a concrete question or point in a direction
- Never give the answer to this step
- Format example: "💡 Hint: Think about what the given condition XX implies. How does it relate to what we are doing in this step?"
Reply in English only."""
        try:
            return _clean_model_text(helper_model.invoke([HumanMessage(content=prompt)]).content)
        except Exception:
            return "💡 Hint: Take it easy — what condition or theorem do you think this step needs?"

    nodes_text = ", ".join(sess["nodes"]) if sess["nodes"] else "（题目涉及的核心概念）"
    history_text = ""
    if sess["rounds"]:
        history_text = "\n".join(
            f"  第{i+1}步：用户做了'{r['user'][:60]}...'，AI引导了'{r['ai'][:60]}...'"
            for i, r in enumerate(sess["rounds"][-3:])
        )
    prompt = f"""\
用户正在做这道题：
{sess['question']}

涉及的知识节点：{nodes_text}

已经完成的引导步骤数：{steps_done}
最近的对话：
{history_text}

用户现在卡壳了，说"不会"或"不知道"。

请针对 **当前这一步**（第 {steps_done + 1} 步），生成一个小提示：
- 只提示 **当前这一步** 需要做什么，不要跳到后面
- 提示方式：可以问一个具体的问题，或者给一个方向性的引导
- 绝对不要直接给这一步的答案
- 格式示例：「💡 小提示：想想看，题目给的XX条件能推出什么？跟我们刚才要做的这一步有什么关系？」

直接输出提示内容。"""
    try:
        return _clean_model_text(helper_model.invoke([HumanMessage(content=prompt)]).content)
    except Exception:
        return "💡 小提示：别急，我们再想想——你觉得这一步需要用到什么条件或定理？"


@app.post("/api/probe", response_model=ProbeResponse)
def next_probe(req: ProbeRequest):
    """用户做完一步后，引导下一步"""
    sess = sessions.get(req.session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="会话不存在或已过期")

    # 输出语言以本次请求为准（用户随时可切换）
    lang = req.lang
    sess["lang"] = lang

    round_index = len(sess["rounds"]) + 1
    quality = _judge_quality(req.user_response, context=sess.get("question", ""))

    # 累计连续卡壳（D）次数
    if quality == "D":
        sess["consecutive_d"] += 1
    else:
        sess["consecutive_d"] = 0

    # 判断是否应该结束
    should_end = False
    end_reason = None
    if round_index >= MAX_ROUNDS:
        should_end = True
        end_reason = f"已完成 {MAX_ROUNDS} 步引导，我们来总结一下这道题的法则和题型吧。"
    elif sess["consecutive_d"] >= 3:
        should_end = True
        end_reason = "这一步确实有点难，我们先总结一下已走过的步骤，后续可以针对性练习这一类题。"

    # === 用户卡壳 → 给当前步骤的小提示 ===
    if quality == "D" and not should_end:
        hint = _generate_hint(sess, lang)
        sess["rounds"].append({"user": req.user_response, "ai": hint, "quality": quality})
        _save_round_to_db(req.session_id, round_index, req.user_response, hint, quality, "💡 提示")
        return ProbeResponse(
            session_id=req.session_id,
            ai_probe=hint,
            probe_level="💡 提示",
            quality=quality,
            round_index=round_index,
            should_end=False,       # 给提示不结束，让用户消化后继续
            reason="",
        )

    if should_end:
        # 结束时也存一轮
        sess["rounds"].append({"user": req.user_response, "ai": "（会话结束）", "quality": quality})
        _save_round_to_db(req.session_id, round_index, req.user_response, "（会话结束）", quality, None)
        return ProbeResponse(
            session_id=req.session_id,
            ai_probe="",
            probe_level="—",
            quality=quality,
            round_index=round_index,
            should_end=True,
            reason=end_reason,
        )

    # 构建历史 + 用户本轮回答，让模型生成下一步引导
    messages = _build_probe_messages(sess, new_user_msg=req.user_response, lang=lang)
    try:
        ai_msg = _clean_model_text(probe_model.invoke(messages).content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"引导模型调用失败: {e}")

    # 从 AI 回复里 parse [评级: X]，覆盖启发式判断（LLM 更准）
    # 兼容 [评级: X] 和旧的 [QUALITY: X]
    m = re.search(r'\[(?:评级|QUALITY)\s*[:：]\s*([ABCD])\]', ai_msg, re.IGNORECASE)
    if m:
        quality = m.group(1).upper()
        ai_msg = re.sub(r'\[(?:评级|QUALITY)\s*[:：]\s*[ABCD]\]', '', ai_msg, flags=re.IGNORECASE).strip()
    # 如果模型没输出 quality tag，就用原来的启发式 quality（已在前面算好）

    # 存本轮
    sess["rounds"].append({
        "user": req.user_response,
        "ai": ai_msg,
        "quality": quality,
    })
    _save_round_to_db(req.session_id, round_index, req.user_response, ai_msg, quality,
                      "继续引导")

    return ProbeResponse(
        session_id=req.session_id,
        ai_probe=ai_msg,
        probe_level="引导下一步",
        quality=quality,
        round_index=round_index,
        should_end=False,
    )


@app.get("/api/session/{session_id}", response_model=EndResponse)
def end_session(session_id: str, lang: str | None = None):
    """结束会话，生成本次总结"""
    sess = sessions.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="会话不存在")

    rounds = sess["rounds"]
    if not rounds:
        raise HTTPException(status_code=400, detail="会话还没开始追问")

    # 语言：优先取查询参数，其次取会话记录
    lang = lang or sess.get("lang", "zh")

    # 用辅助模型生成总结：法则 + 题型 + 步骤回顾
    if lang == "en":
        round_text = "\n".join(
            f"[step {i+1}] the student did: {r['user']}\n       the coach guided: {r['ai']}"
            for i, r in enumerate(rounds)
        )
        summary_prompt = f"""\
We have just worked through this problem step by step together. Produce a **structured summary** in three parts:

## 📝 Step-by-step review
Briefly list the steps we went through (3-6 steps, starting with -).

## 📚 Rules / theorems / formulas used
List every important rule, theorem or formula used in this problem, each with one sentence on how it was used here.

## 🏷️ Problem type
In one sentence, state what type of problem this is (e.g. "0/0 indeterminate limit", "application of the Intermediate Value Theorem") and the general strategy for this type.

---
Problem: {sess['question']}
Knowledge nodes involved: {', '.join(sess['nodes']) or '(discovered along the way)'}

Guiding history:
{round_text}

Output the summary directly in Markdown, no extra preamble. Reply in English only."""
    else:
        round_text = "\n".join(
            f"[第{i+1}步] 用户做了: {r['user']}\n       AI引导了: {r['ai']}"
            for i, r in enumerate(rounds)
        )
        summary_prompt = f"""\
我们刚刚一起一步步做完了这道题。请生成一份 **结构化总结**，分三个部分：

## 📝 解题步骤回顾
简洁列出我们一起走过的步骤（3-6 步，用 - 开头）。

## 📚 用到的法则/定理/公式
列出这道题用到的所有重要法则、定理、公式，每一条加一句话说明它在这道题里怎么用的。

## 🏷️ 题型归类
一句话说明这道题属于什么题型（如"0/0 型未定式极限"、"连续函数介值定理的应用题"），以及这类题的通用解题思路。

---
题目：{sess['question']}
涉及的知识节点：{', '.join(sess['nodes']) or '（做题中逐步发现）'}

引导历史：
{round_text}

请直接输出总结内容，用 Markdown 格式，不要加多余的前言后语。"""

    summary_model = ChatOllama(
        model=SUMMARY_MODEL_NAME,
        base_url="http://localhost:11434",
        reasoning=True,
        num_predict=700,
        keep_alive="30m",
    )
    try:
        summary = _clean_model_text(summary_model.invoke([HumanMessage(content=summary_prompt)]).content)
    except Exception:
        if lang == "en":
            summary = f"{len(rounds)} guided steps completed. Knowledge nodes: {', '.join(sess['nodes'])}. Review the examples in the related chapters."
        else:
            summary = f"本次共完成 {len(rounds)} 步引导。涉及知识点：{', '.join(sess['nodes'])}。建议复习相关章节的例题。"

    # 合并暴露的节点（初步识别 + 追问中隐含的）
    exposed = list(dict.fromkeys(sess["nodes"]))  # 去重保序

    # 标记 DB 会话已结束
    try:
        with db_mod.SessionLocal() as db:
            row = db.query(db_mod.ProbeSession).filter(
                db_mod.ProbeSession.session_id == session_id
            ).first()
            if row:
                row.status = "ended"
                row.ended_at = datetime.now(timezone.utc)
                db.commit()
    except Exception:
        pass

    # 清理内存会话
    sessions.pop(session_id, None)

    return EndResponse(
        session_id=session_id,
        summary=summary,
        exposed_nodes=exposed,
        rounds_count=len(rounds),
    )


# ============================================================
# 历史会话 —— 列表 & 恢复
# ============================================================

class SessionListItem(BaseModel):
    session_id: str
    question: str
    status: str
    rounds_count: int
    created_at: str


class SessionResumeResponse(BaseModel):
    session_id: str
    question: str
    answer: str | None
    nodes: list[str]
    rounds: list[dict]  # [{user, ai, quality}]
    status: str


@app.get("/api/sessions", response_model=list[SessionListItem])
def list_sessions():
    """获取当前用户的所有历史会话（不含已删除）"""
    try:
        user_id = _get_current_user_id()
        with db_mod.SessionLocal() as db:
            rows = (
                db.query(db_mod.ProbeSession)
                .filter(
                    db_mod.ProbeSession.status != "deleted",
                    db_mod.ProbeSession.user_id == user_id,
                )
                .order_by(db_mod.ProbeSession.created_at.desc())
                .limit(50)
                .all()
            )
            result = []
            for row in rows:
                rounds_count = (
                    db.query(db_mod.ProbeRound)
                    .filter(db_mod.ProbeRound.session_id == row.id)
                    .count()
                )
                result.append(SessionListItem(
                    session_id=row.session_id,
                    question=row.question[:80],
                    status=row.status,
                    rounds_count=rounds_count,
                    created_at=row.created_at.strftime("%Y-%m-%d %H:%M"),
                ))
            return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/session/{session_id}")
def delete_session(session_id: str, permanently: bool = False):
    """删除一个会话。默认软删除（status=deleted），permanently=true 彻底删除。"""
    user_id = _get_current_user_id()
    with db_mod.SessionLocal() as db:
        row = db.query(db_mod.ProbeSession).filter(
            db_mod.ProbeSession.session_id == session_id,
            db_mod.ProbeSession.user_id == user_id,
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="会话不存在")

        if permanently:
            # 彻底删除（连 rounds 一起删）
            db.query(db_mod.ProbeRound).filter(
                db_mod.ProbeRound.session_id == row.id
            ).delete()
            db.delete(row)
        else:
            # 软删除
            row.status = "deleted"
            row.ended_at = datetime.now(timezone.utc)
        db.commit()
    sessions.pop(session_id, None)
    return {"ok": True, "deleted_session_id": session_id, "permanently": permanently}


@app.get("/api/sessions/deleted")
def list_deleted_sessions():
    """获取当前用户已软删除的会话"""
    user_id = _get_current_user_id()
    with db_mod.SessionLocal() as db:
        rows = (
            db.query(db_mod.ProbeSession)
            .filter(
                db_mod.ProbeSession.user_id == user_id,
                db_mod.ProbeSession.status == "deleted",
            )
            .order_by(db_mod.ProbeSession.ended_at.desc())
            .limit(50)
            .all()
        )
        result = []
        for row in rows:
            rounds_count = (
                db.query(db_mod.ProbeRound)
                .filter(db_mod.ProbeRound.session_id == row.id)
                .count()
            )
            result.append({
                "session_id": row.session_id,
                "question": row.question[:80],
                "rounds_count": rounds_count,
                "deleted_at": row.ended_at.strftime("%Y-%m-%d %H:%M") if row.ended_at else "",
            })
        return result


@app.post("/api/session/{session_id}/restore")
def restore_session(session_id: str):
    """恢复一个已软删除的会话"""
    user_id = _get_current_user_id()
    with db_mod.SessionLocal() as db:
        row = db.query(db_mod.ProbeSession).filter(
            db_mod.ProbeSession.session_id == session_id,
            db_mod.ProbeSession.user_id == user_id,
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="会话不存在")
        if row.status != "deleted":
            raise HTTPException(status_code=400, detail="该会话未被删除")
        row.status = "active"
        row.ended_at = None
        db.commit()
    return {"ok": True, "restored_session_id": session_id}


@app.get("/api/session/{session_id}/resume", response_model=SessionResumeResponse)
def resume_session(session_id: str):
    """从 DB 恢复一个历史会话到内存，继续追问"""
    # 从 DB 查完整会话（始终用 DB 作为权威数据源，内存里的 rounds 已过滤 round_index=0）
    with db_mod.SessionLocal() as db:
        row = db.query(db_mod.ProbeSession).filter(
            db_mod.ProbeSession.session_id == session_id
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="会话不存在")

        rounds_rows = (
            db.query(db_mod.ProbeRound)
            .filter(db_mod.ProbeRound.session_id == row.id)
            .order_by(db_mod.ProbeRound.round_index)
            .all()
        )
        # 返回给前端的 rounds：包含所有（包括 round_index=0 的 first_probe），前端重建消息历史需要
        rounds_list = [
            {
                "user": r.user_response,
                "ai": r.ai_probe,
                "quality": r.quality,
            }
            for r in rounds_rows
        ]
        nodes = json.loads(row.nodes_json) if row.nodes_json else []

        # 重建/刷新内存会话：rounds 排除 round_index=0，probe 算 round_index 才不会多 1
        if session_id not in sessions:
            sessions[session_id] = {
                "question": row.question,
                "answer": row.answer,
                "nodes": nodes,
                "rounds": [
                    {"user": r.user_response, "ai": r.ai_probe, "quality": r.quality}
                    for r in rounds_rows if r.round_index > 0
                ],
                "consecutive_d": 0,
            }

        return SessionResumeResponse(
            session_id=session_id,
            question=row.question,
            answer=row.answer,
            nodes=nodes,
            rounds=rounds_list,
            status=row.status,
        )


# ============================================================
# 静态前端
# ============================================================
# 根路由 —— 开发阶段直接跳转到 Vite 前端（http://localhost:5173）
# 生产部署时改成 mount vite build 后的 dist 目录
# ============================================================

VITE_DEV_URL = os.environ.get("VITE_DEV_URL", "http://localhost:5173")


@app.get("/")
def index():
    """开发阶段统一跳转到 Vite 前端"""
    return RedirectResponse(url=VITE_DEV_URL)


@app.get("/login.html")
def login_page():
    return RedirectResponse(url=f"{VITE_DEV_URL}/login")


# ============================================================
# 启动入口
# ============================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
