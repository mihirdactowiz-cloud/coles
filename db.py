import json
import mysql.connector

def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="actowiz",
        database="coles"
    )

def initialize_database():
    """Creates the products extraction table with native JSON support."""
    conn = get_db_connection()
    cur = conn.cursor()
    
    cur.execute("""
        CREATE TABLE IF NOT EXISTS product_details (
            productId INT PRIMARY KEY,
            brandId BIGINT,
            brandName VARCHAR(255),
            category VARCHAR(255),
            subCategory VARCHAR(255),
            productName VARCHAR(255),
            productDescription TEXT,
            size VARCHAR(100),
            productLongDescription TEXT,
            productVariations JSON,
            availability BOOLEAN,
            finalPrice DECIMAL(10, 2),
            comparablePrice VARCHAR(100),
            product_url TEXT,
            extracted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    cur.close()
    conn.close()

def save_product_to_db(p_data):
    """Inserts or updates scraped product data into MySQL."""
    conn = get_db_connection()
    cur = conn.cursor()
    
    sql = """
        INSERT INTO product_details (
            productId, brandId, brandName, category, subCategory, 
            productName, productDescription, size, productLongDescription, 
            productVariations, availability, finalPrice, comparablePrice, product_url
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE 
            brandId=VALUES(brandId), brandName=VALUES(brandName), category=VALUES(category),
            subCategory=VALUES(subCategory), productName=VALUES(productName), 
            productDescription=VALUES(productDescription), size=VALUES(size), 
            productLongDescription=VALUES(productLongDescription), productVariations=VALUES(productVariations),
            availability=VALUES(availability), finalPrice=VALUES(finalPrice), 
            comparablePrice=VALUES(comparablePrice), product_url=VALUES(product_url)
    """
    
    params = (
        p_data["productId"],
        p_data["brandId"],
        p_data["brandName"],
        p_data["category"],
        p_data["subCategory"],
        p_data["productName"],
        p_data["productDescription"],
        p_data["size"],
        p_data["productLongDescription"],
        json.dumps(p_data["productVariations"]),
        p_data["availability"],
        p_data["finalPrice"],
        p_data["comparablePrice"],
        p_data["product_url"] 
    )
    
    cur.execute(sql, params)
    conn.commit()
    cur.close()
    conn.close()

def fetch_pending_urls(worker_id=0, total_workers=1):
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    
    query = """
        SELECT id, url 
        FROM urls_subset 
        WHERE status = 'pending' AND (id % %s) = %s;
    """
    
    cur.execute(query, (total_workers, worker_id))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

def update_url_pipeline_status(url_id, status):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("UPDATE urls_subset SET status = %s WHERE id = %s", (status, url_id))
    conn.commit()
    cur.close()
    conn.close()