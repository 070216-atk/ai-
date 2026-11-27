# test_ollama.py —— 验证 Ollama + LangChain + 追问逻辑 能跑通
# 用法：先确保 Ollama 服务在跑（默认 http://localhost:11434），然后：
#   .\venv\Scripts\Activate.ps1
#   python test_ollama.py

from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage

# ===== 1. 两个模型（追问用强模型，辅助用小模型）=====
# ⚠️ model 名称要和 `ollama list` 里的 NAME 完全一致
probe_model = ChatOllama(
    model="deepseek-r1:8b",
    temperature=0.3,
    base_url="http://localhost:11434",
)
helper_model = ChatOllama(
    model="qwen3.5:4b",
    temperature=0.1,
    base_url="http://localhost:11434",
)


def test_probe():
    """验证追问模型能生成苏格拉底式追问"""
    print("=" * 60)
    print("【追问模型测试 —— deepseek-r1:8b】")
    print("-" * 60)
    messages = [
        SystemMessage(content="""
你是苏格拉底式追问助手。用户正在做高等数学题目。
你的任务不是直接给答案，而是针对用户的解题思路追问盲区。
追问分 4 个层级：
L1 回忆：你用了 X，前提条件是什么？
L2 辨析：为什么用 X 而不是 Y？
L3 溯源：X 的本质是什么？
L4 迁移：如果条件改成 Z，你会怎么调整？
每次只问一个问题，语气要像老师但不生硬。
"""),
        HumanMessage(content="""
题目：求 lim(x→0) sin(x)/x
我的解法：用洛必达法则，分子分母求导后是 cos(x)/1，代入 x=0 得 1。
"""),
    ]
    response = probe_model.invoke(messages)
    print(f"AI 追问：\n{response.content}\n")


def test_helper():
    """验证辅助模型能提取知识节点"""
    print("=" * 60)
    print("【辅助模型测试 —— qwen3.5:4b】")
    print("-" * 60)
    result = helper_model.invoke([
        HumanMessage(content="""
从下面的解题思路中，提取用户用到的关键概念（知识节点）。
每个节点一行，以"- "开头。不要多余解释。

解题思路：用洛必达法则求 0/0 型未定式极限，分子分母分别求导后再代入。
""")
    ])
    print(f"提取结果：\n{result.content}\n")


if __name__ == "__main__":
    test_probe()
    test_helper()
    print("=" * 60)
    print("✅ 全部测试通过！Ollama + LangChain 链路跑通。")
