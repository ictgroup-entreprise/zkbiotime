import mysql.connector

try:
    conn = mysql.connector.connect(
        host='127.0.0.1',
        port=3306, # Default, need to confirm if ZK uses 3306 or 3308 usually
        user='link2ictgroup',
        password='ictgroupuser123#',
        database='db_zkbiotime'
    )
    cursor = conn.cursor()
    cursor.execute("SHOW TABLES LIKE '%shift%'")
    print("Shift Tables:", cursor.fetchall())
    
    cursor.execute("SHOW TABLES LIKE '%schedule%'")
    print("Schedule Tables:", cursor.fetchall())
    
    cursor.execute("SHOW TABLES LIKE '%att%'")
    # limit output
    print("Att Tables (first 10):", cursor.fetchmany(10))

    conn.close()
    print("Connection successful")
except Exception as e:
    print(f"Error: {e}")
