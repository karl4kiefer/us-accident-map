import mysql.connector

conn = mysql.connector.connect(
    host = "100.72.56.93",
    port = 3306,
    user = "testuser",
    password = "password123!",
    database = "AccidentDB"
)

if conn.is_connected():
    print("Successfully connected to Linux VM MySQL!")
    cursor = conn.cursor()
    cursor.execute("SELECT DATABASE();")
    print("Connected to database:", cursor.fetchone()[0])
    cursor.close()
    conn.close()