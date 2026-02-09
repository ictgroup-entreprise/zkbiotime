import mysql.connector
from datetime import datetime

REMOTE_DB_CONFIG = {
    'host': '217.154.9.31',
    'user': 'link2ictgroup',
    'password': 'ictgroupuser123',
    'database': 'db_rdc_enf'
}

def fix_types():
    print("Starting Type Correction (1/2 Alternation)...")
    try:
        conn = mysql.connector.connect(**REMOTE_DB_CONFIG)
        cursor = conn.cursor()
        
        # 1. Fetch all pointages ordered by Person, then Time
        query = """
        SELECT id_pointage, id_personnel, date_pointage, type_pointage 
        FROM personnel_pointage 
        ORDER BY id_personnel ASC, date_pointage ASC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        
        print(f"Fetched {len(rows)} records.")
        
        updates = []
        
        # 2. Iterate and determine correct type
        # Tracker: (person_id, date_string) -> count
        current_group_key = None
        current_count = 0
        
        for row in rows:
            r_id, r_person, r_datetime, r_type = row
            
            # Group key: specific day for specific person
            # Assuming r_datetime is datetime object
            r_date_str = str(r_datetime.date())
            group_key = (r_person, r_date_str)
            
            if group_key != current_group_key:
                # New Group (New person or New Day) -> Reset sequence
                current_group_key = group_key
                current_count = 0
            
            # Calculate Expected Type
            # 0 count -> type 1
            # 1 count -> type 2
            # 2 count -> type 1 ...
            expected_type = (current_count % 2) + 1
            
            if r_type != expected_type:
                # Need Update
                updates.append((expected_type, r_id))
            
            current_count += 1
            
        print(f"Identified {len(updates)} records requiring correction.")
        
        # 3. Apply Updates
        if updates:
            update_sql = "UPDATE personnel_pointage SET type_pointage = %s WHERE id_pointage = %s"
            cursor.executemany(update_sql, updates)
            conn.commit()
            print(f"Successfully updated {len(updates)} records.")
        else:
            print("all records are already correct.")
            
        conn.close()

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    fix_types()
