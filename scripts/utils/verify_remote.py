import mysql.connector

REMOTE_DB_CONFIG = {
    'host': '217.154.9.31',
    'user': 'link2ictgroup',
    'password': 'ictgroupuser123',
    'database': 'db_rdc_enf'
}

def verify():
    conn = mysql.connector.connect(**REMOTE_DB_CONFIG)
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM personnel_pointage_coupon")
    rows = cursor.fetchall()
    
    print(f"Total Records: {len(rows)}")
    print("Data:")
    print("id | coupon | Start | End | Date")
    for row in rows:
        # row: id, coupon, heureD, heureF, date_coupon, creation...
        print(f"{row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]}")

    conn.close()

if __name__ == "__main__":
    verify()
