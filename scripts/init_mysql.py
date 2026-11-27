"""
一次性脚本：读取 .env 密码，创建 MySQL 数据库 socratic_probe
密码不出现在 shell 命令里，只在 Python 进程内存中
"""
from pathlib import Path
import pymysql
from dotenv import load_dotenv
import os

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

host = os.environ.get("MYSQL_HOST", "localhost")
port = int(os.environ.get("MYSQL_PORT", "3306"))
user = os.environ.get("MYSQL_USER", "root")
pwd  = os.environ.get("MYSQL_PASS")
db   = os.environ.get("MYSQL_DB", "socratic_probe")

if not pwd:
    print("❌ 未找到 MYSQL_PASS，请在 .env 里配好")
    exit(1)

print(f"🔗 连接 MySQL {host}:{port} (user={user})...")
conn = pymysql.connect(host=host, port=port, user=user, password=pwd, charset="utf8mb4")
cur = conn.cursor()

cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
cur.execute("SHOW DATABASES LIKE %s", (db,))
row = cur.fetchone()
print(f"✅ 数据库就绪: {row[0]}" if row else f"❌ 建库失败")

cur.close(); conn.close()
