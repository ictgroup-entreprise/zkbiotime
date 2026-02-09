import mysql.connector

REMOTE_DB_CONFIG = {
    'host': '217.154.9.31',
    'user': 'link2ictgroup',
    'password': 'ictgroupuser123',
    'database': 'db_rdc_enf'
}

def check_structure():
    conn = mysql.connector.connect(**REMOTE_DB_CONFIG)
    cursor = conn.cursor()
    
    tables_to_check = ['personnel_pointage_coupon', 'personnel_pointage']
    
    print("Checking Remote Tables:")
    for t in tables_to_check:
        try:
            cursor.execute(f"DESCRIBE {t}")
            print(f"\nTable: {t} exists.")
            for col in cursor.fetchall():
                print(f"  {col[0]} {col[1]}")
        except Exception as e:
            print(f"\nTable {t}: Not Found or Error ({e})")

    conn.close()

if __name__ == "__main__":
    check_structure()
