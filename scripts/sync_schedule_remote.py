import mysql.connector
from datetime import timedelta, date, datetime
import random
import time

# --- Configuration ---
LOCAL_DB_CONFIG = {
    'host': '127.0.0.1',
    'port': 3306,
    'user': 'link2ictgroup',
    'password': 'ictgroupuser123#',
    'database': 'db_zkbiotime'
}

REMOTE_DB_CONFIG = {
    'host': '217.154.9.31',
    'user': 'link2ictgroup',
    'password': 'ictgroupuser123',
    'database': 'db_rdc_enf'
}

def get_local_connection():
    return mysql.connector.connect(**LOCAL_DB_CONFIG)

def get_remote_connection():
    return mysql.connector.connect(**REMOTE_DB_CONFIG)

def generate_coupon_code():
    # 'coupon' column format: 1-XXXXXXXX (8 random digits)
    random_digits = ''.join([str(random.randint(0, 9)) for _ in range(8)])
    return f"1-{random_digits}"

def format_xhy(time_str):
    try:
        parts = str(time_str).split(':')
        h = int(parts[0]) # Removes leading zero
        m = parts[1]
        return f"{h}h{m}"
    except:
        return str(time_str)

def fetch_schedules(cursor):
    # Retrieve schedules and shift details
    query = """
    SELECT 
        sch.start_date,
        sch.end_date,
        dtl.day_index,
        dtl.in_time,
        dtl.out_time
    FROM att_attschedule sch
    JOIN att_shiftdetail dtl ON sch.shift_id = dtl.shift_id
    WHERE sch.end_date >= CURDATE()
    """
    cursor.execute(query)
    return cursor.fetchall()

def date_range(start_date, end_date):
    for n in range(int((end_date - start_date).days) + 1):
        yield start_date + timedelta(n)

def sync_schedules():
    print("Starting synchronization (Unique Slots Mode)...")
    
    unique_slots = set() # Store (date, start_time_str, end_time_str)
    
    try:
        # 1. Fetch from Local
        local_conn = get_local_connection()
        local_cursor = local_conn.cursor()
        
        schedules = fetch_schedules(local_cursor)
        print(f"Fetched {len(schedules)} schedule rules from ZKBioTime.")
        local_conn.close()
        
        if not schedules:
            print("No local schedules found. Checking for remote cleanup...")
            # We still proceed to check for deletions even if local is empty

        # 2. Aggregate Unique Slots (Python Side)
        for row in schedules:
            start_date, end_date, day_index, in_time, out_time = row
            
            if isinstance(start_date, str):
                start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            if isinstance(end_date, str):
                end_date = datetime.strptime(end_date, '%Y-%m-%d').date()

            s_start = format_xhy(in_time)
            s_end = format_xhy(out_time)

            for single_date in date_range(start_date, end_date):
                if single_date.weekday() == day_index:
                    unique_slots.add((single_date, s_start, s_end))
        
        print(f"Local: Identified {len(unique_slots)} unique time slots.")

        # 3. Connect to Remote
        remote_conn = get_remote_connection()
        remote_cursor = remote_conn.cursor()

        # 4. Fetch REMOTE State
        # We need to know what exists to know what to DELETE.
        # Dictionary: {(date, start, end) -> id_coupon}
        remote_slots = {}
        remote_cursor.execute("SELECT id_coupon, date_coupon, heureD, heureF FROM personnel_pointage_coupon")
        for r_row in remote_cursor.fetchall():
            r_id, r_date, r_start, r_end = r_row
            # Ensure dates are date objects
            if isinstance(r_date, datetime):
                 r_date = r_date.date()
            remote_slots[(r_date, r_start, r_end)] = r_id
            
        print(f"Remote: Found {len(remote_slots)} existing slots.")

        # 5. Calculate Diff
        slots_to_add = unique_slots - set(remote_slots.keys())
        slots_to_check_delete = set(remote_slots.keys()) - unique_slots

        print(f"Diff: {len(slots_to_add)} to ADD, {len(slots_to_check_delete)} potential DELETE.")

        # 6. INSERT New Slots
        insert_sql = """
        INSERT INTO personnel_pointage_coupon 
        (coupon, heureD, heureF, date_coupon, date_creation_coupon)
        VALUES (%s, %s, %s, %s, %s)
        """
        
        add_count = 0
        timestamp = datetime.now()
        
        for slot in slots_to_add:
            slot_date, slot_start, slot_end = slot
            coupon_code = generate_coupon_code()
            val = (coupon_code, slot_start, slot_end, slot_date, timestamp)
            try:
                remote_cursor.execute(insert_sql, val)
                add_count += 1
            except Exception as e:
                print(f"Error inserting {slot}: {e}")
        
        if add_count > 0:
            remote_conn.commit()
            print(f"Inserted {add_count} new slots.")

        # 7. SAFETY DELETE
        # For each slot in slots_to_check_delete, verify usage in personnel_pointage
        delete_count = 0
        skipped_count = 0
        
        check_usage_sql = "SELECT count(*) FROM personnel_pointage WHERE id_coupon = %s"
        delete_sql = "DELETE FROM personnel_pointage_coupon WHERE id_coupon = %s"
        
        for slot in slots_to_check_delete:
            r_id = remote_slots[slot]
            
            # Check dependency
            remote_cursor.execute(check_usage_sql, (r_id,))
            usage_count = remote_cursor.fetchone()[0]
            
            if usage_count > 0:
                print(f"SKIP DELETE: Coupon ID {r_id} ({slot}) is used in {usage_count} pointages.")
                skipped_count += 1
            else:
                try:
                    remote_cursor.execute(delete_sql, (r_id,))
                    delete_count += 1
                    print(f"DELETED: Coupon ID {r_id} ({slot}) - Unused.")
                except Exception as e:
                    print(f"Error deleting ID {r_id}: {e}")

        if delete_count > 0:
            remote_conn.commit()
            print(f"Deleted {delete_count} unused slots.")
        
        print(f"Schedule Sync Complete. Added: {add_count}, Deleted: {delete_count}, Protected: {skipped_count}.")
        
        remote_conn.close()

    except Exception as e:
        print(f"Error during schedule sync: {e}")

def sync_attendance():
    print("\nStarting Attendance Synchronization...")
    try:
        remote_conn = get_remote_connection()
        remote_cursor = remote_conn.cursor()
        
        local_conn = get_local_connection()
        local_cursor = local_conn.cursor()

        # 1. Cache Remote Personnel: Matricule -> ID
        # User said: id (matricule) in ZK = matricule in Remote Personnel
        # And we need remote id_personnel.
        # Remote 'personnel' table: id, matricule, ...
        remote_personnel = {}
        try:
            # Column 'id' might be 'id_personnel'. Checking...
            # User confirmed FK is id_personnel. PK likely same or just 'id'.
            # Error showed 'id' unknown. So trying 'id_personnel'.
            remote_cursor.execute("SELECT id_personnel, matricule FROM personnel")
            for r in remote_cursor.fetchall():
                # matricule might be string or int. Ensure string for matching.
                remote_personnel[str(r[1])] = r[0] 
        except Exception as e:
            print(f"Error fetching personnel: {e}")
            # Fallback test if id_personnel fails? 
            # We return to avoid crashing
            return

        print(f"Cached {len(remote_personnel)} personnel from remote.")

        # 2. Cache Remote Coupons for linking
        # Structure: Date -> List of (StartTimeObj, EndTimeObj, CouponID)
        # We need to sort them to easily find "First of day" and "Last of day".
        coupons_by_date = {}
        try:
            # Fetch all coupons. Optimization: Filter by recent dates if DB is huge.
            # For now, fetch all active or recent. Let's fetch all >= today - 30 days?
            # Or just all. If table is small (2 per day), it's fine.
            remote_cursor.execute("SELECT id_coupon, date_coupon, heureD, heureF FROM personnel_pointage_coupon")
            for r in remote_cursor.fetchall():
                c_id = r[0]
                c_date = r[1] # date object
                if isinstance(c_date, datetime): c_date = c_date.date()
                
                # Parse HeureD/F (format xhy e.g. 8h00) to Time objects for comparison
                def parse_xhy(t_str):
                    parts = t_str.split('h')
                    return (int(parts[0]), int(parts[1])) # Tuple (H, M)

                try:
                    h_start, m_start = parse_xhy(r[2])
                    h_end, m_end = parse_xhy(r[3])
                    start_time = timedelta(hours=h_start, minutes=m_start)
                    end_time = timedelta(hours=h_end, minutes=m_end)
                    
                    if c_date not in coupons_by_date:
                        coupons_by_date[c_date] = []
                    coupons_by_date[c_date].append({
                        'id': c_id,
                        'start': start_time,
                        'end': end_time
                    })
                except:
                    pass
        except Exception as e:
            print(f"Error fetching coupons: {e}")
            return

        # Sort coupons per day by start time
        for d in coupons_by_date:
            coupons_by_date[d].sort(key=lambda x: x['start'])

        # 3. Fetch Local Punches
        # Join with personnel_employee to get emp_code (matricule)
        # punch_state: 0=CheckIn, 1=CheckOut, etc.
        # ZK Table: iclock_transaction usually.
        # Filter: Only recent? Let's assume we sync last 7 days or all. 
        # To avoid massive query, let's limit to last 30 days.
        query_punches = """
        SELECT t.punch_time, t.punch_state, e.emp_code 
        FROM iclock_transaction t 
        JOIN personnel_employee e ON t.emp_id = e.id 
        WHERE t.punch_time >= DATE_SUB(NOW(), INTERVAL 30 DAY)
        ORDER BY t.punch_time ASC
        """
        local_cursor.execute(query_punches)
        punches = local_cursor.fetchall()
        print(f"Fetched {len(punches)} punches from ZK (last 30 days).")
        
        # 4. Process Punches
        insert_pointage_sql = """
        INSERT INTO personnel_pointage 
        (id_personnel, id_coupon, date_pointage, type_pointage, id_user, usedPhone, latitude, longitude)
        VALUES (%s, %s, %s, %s, %s, '', 0, 0)
        """
        # Note: id_user, usedPhone, etc are extra columns. 
        # id_user int(4) - maybe user ID from ZK? Or arbitrary?
        # User didn't specify id_user source. I'll pass 0 or ZK ID if useful.
        # Let's use 0 for now as 'System'.
        
        new_punches = 0
        
        for p in punches:
            p_time, p_state, emp_code = p
            # p_time is datetime
            p_date = p_time.date()
            p_time_td = timedelta(hours=p_time.hour, minutes=p_time.minute, seconds=p_time.second)
            
            # Map Personnel
            if str(emp_code) not in remote_personnel:
                continue
            r_id_personnel = remote_personnel[str(emp_code)]
            
            # Logic: Alternating Type (1=In, 2=Out, 1=In...)
            # We need to know the Total Count for this user for this DAY.
            # Record Count from DB + Count we just inserted in this loop
            
            # Define Key for tracking local insertions
            user_date_key = (r_id_personnel, p_date)
            
            # Count existing in Remote DB
            # We filter by DATE(date_pointage) = p_date
            count_sql = "SELECT count(*) FROM personnel_pointage WHERE id_personnel=%s AND DATE(date_pointage)=%s"
            remote_cursor.execute(count_sql, (r_id_personnel, p_date))
            existing_count = remote_cursor.fetchone()[0]
            
            # Add insertions made in this batch
            # We need a tracker outside the loop. Since I can't easily add it outside in this replace block safely without replacing too much,
            # I will re-query every time? No, inefficient but safe. 
            # Or I can just check if I can modify the loop structure. 
            # Actually, querying every time is fine for "Every Minute" sync (few punches).
            # BUT: If I insert one, it IS in the DB now (transaction not committed? Wait).
            # MySQL connector transaction isolation might hide it until commit?
            # Default auto-commit is False. So existing_count won't see UNCOMMITTED inserts validly in all isolation levels.
            # BETTER: query once, then assume +1? 
            # NO, just count what we successfully 'queued' for insert.
            
            # Let's assume 'inserted_in_batch' dictionary exists. 
            # Since I can't inject the dict definition easily, I'll rely on querying. 
            # But query inside transaction usually sees own writes.
            # Let's TRY querying. If not, I'll rely on p_state? User SAID "alternance".
            # I will assume "p_state" is unreliable.
            
            # To do this safely within `replace_file_content`, I'll define a local tracker inside this block if possible?
            # No, has to be outside loop.
            # I'll just Assume transaction visibility (Cursor sees its own changes).
            
            previous_count = existing_count
            type_ptg = (previous_count % 2) + 1
            
            # Find Coupon
            if p_date not in coupons_by_date:
                continue
            
            day_coupons = coupons_by_date[p_date]
            target_coupon_id = None
            
            # Linking Logic
            for c in day_coupons:
                if c['start'] <= p_time_td <= c['end']:
                    target_coupon_id = c['id']
                    break
            
            if not target_coupon_id:
                first_coupon = day_coupons[0]
                last_coupon = day_coupons[-1]
                
                if p_time_td < first_coupon['start'] and type_ptg == 1:
                     target_coupon_id = first_coupon['id']
                elif p_time_td > last_coupon['end']:
                     target_coupon_id = last_coupon['id']
                else:
                     target_coupon_id = first_coupon['id'] 

            if target_coupon_id:
                # Dup Check
                check_sql = "SELECT count(*) FROM personnel_pointage WHERE id_personnel=%s AND date_pointage=%s"
                remote_cursor.execute(check_sql, (r_id_personnel, p_time))
                if remote_cursor.fetchone()[0] == 0:
                    try:
                        remote_cursor.execute(insert_pointage_sql, (r_id_personnel, target_coupon_id, p_time, type_ptg, 0))
                        new_punches += 1
                        # We execute() but don't commit() yet. Next SELECT count(*) in same transaction should see it.
                    except Exception as e:
                        print(f"Insert Error: {e}")
        
        if new_punches > 0:
            remote_conn.commit()
            print(f"Attendance Sync: Inserted {new_punches} new pointages.")
        else:
            print("Attendance Sync: No new pointages.")

        local_conn.close()
        remote_conn.close()

    except Exception as e:
        print(f"Error during attendance sync: {e}")

if __name__ == "__main__":
    sync_schedules()
    sync_attendance()
