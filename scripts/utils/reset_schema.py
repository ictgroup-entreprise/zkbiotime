import mysql.connector

REMOTE_DB_CONFIG = {
    'host': '217.154.9.31',
    'user': 'link2ictgroup',
    'password': 'ictgroupuser123',
    'database': 'db_rdc_enf'
}

def reset_schema():
    conn = mysql.connector.connect(**REMOTE_DB_CONFIG)
    cursor = conn.cursor()
    
    print("Dropping old table...")
    cursor.execute("DROP TABLE IF EXISTS personnel_pointage_coupon")
    
    print("Creating new table with correct schema...")
    create_sql = """
    CREATE TABLE personnel_pointage_coupon (
      `id_coupon` int(11) NOT NULL AUTO_INCREMENT,
      `coupon` varchar(255) NOT NULL,
      `heureD` varchar(10) NOT NULL,
      `heureF` varchar(10) NOT NULL,
      `date_coupon` date NOT NULL,
      `date_creation_coupon` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id_coupon`),
      UNIQUE KEY `unique_slot` (`date_coupon`, `heureD`, `heureF`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """
    cursor.execute(create_sql)
    print("Table created successfully.")
    conn.close()

if __name__ == "__main__":
    reset_schema()
