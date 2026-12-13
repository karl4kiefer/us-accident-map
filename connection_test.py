########################################################
# Final Project: US Accident Map
# connection_test.py: test connection to database
# Authors: Karl Kiefer, Nicholas Price, Aidan Vesto
# Date: Dec 12, 2026
#######################################################

import mysql.connector

conn = mysql.connector.connect(
    host = "100.72.56.93", #ip address of server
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