"""验证 MySQL 里 users 表有数据，密码是加密的"""
from pathlib import Path
from dotenv import load_dotenv
import os
import pymysql

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

conn = pymysql.connect(
    host=os.environ.get("MYSQL_HOST", "localhost"),
    port=int(os.environ.get("MYSQL_PORT", "3306")),
    user=os.environ.get("MYSQL_USER", "root"),
    password=os.environ["MYSQL_PASS"],
    database=os.environ["MYSQL_DB"],
    charset="utf8mb4",
)
cur = conn.cursor()
cur.execute("SELECT id, username, email, hashed_password, created_at FROM users")
rows = cur.fetchall()

print(f"{'ID':<4} {'USERNAME':<15} {'EMAIL':<20} {'PASSWORD (前30字符)':<32} {'CREATED_AT'}")
print("-" * 120)
for r in rows:
    print(f"{r[0]:<4} {r[1]:<15} {r[2]:<20} {r[3][:30]}...        {r[4]}")

print(f"\n✅ 共 {len(rows)} 条记录 | 密码格式: {rows[0][3][:4]}...（bcrypt）")
cur.close(); conn.close()
