"""给 email 列加空值支持"""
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

cur.execute("ALTER TABLE users MODIFY COLUMN email VARCHAR(120) NULL UNIQUE")
conn.commit()

cur.execute("DESCRIBE users")
for r in cur.fetchall():
    print(f"  {r[0]:20s} {r[1]:20s} {'NULL' if r[2] == 'YES' else 'NOT NULL':10s} {r[3]}")

cur.close(); conn.close()
print("\n✅ email 列已改为可空")
