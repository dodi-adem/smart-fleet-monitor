import streamlit as st
import pymysql
import pymongo
from neo4j import GraphDatabase
import pandas as pd

st.set_page_config(
    page_title="Smart Fleet Monitor",
    layout="wide"
)

st.title("Smart Fleet Monitor")
st.caption("Query results from MySQL, MongoDB and Neo4j")

MYSQL_HOST     = "fleet_mysql"
MYSQL_PORT     = 3306
MYSQL_USER     = "fleetuser"
MYSQL_PASSWORD = "fleetpass"
MYSQL_DB       = "fleet_db"

MONGO_URI = "mongodb://fleetuser:fleetpass@fleet_mongo:27017/?authSource=admin"
MONGO_DB  = "fleet_telemetry"

NEO4J_URI      = "bolt://fleet_neo4j:7687"
NEO4J_USER     = "neo4j"
NEO4J_PASSWORD = "fleetpass"

@st.cache_resource
def get_mysql():
    return pymysql.connect(
        host        = MYSQL_HOST,
        port        = MYSQL_PORT,
        user        = MYSQL_USER,
        password    = MYSQL_PASSWORD,
        database    = MYSQL_DB,
        cursorclass = pymysql.cursors.DictCursor
    )

@st.cache_resource
def get_mongo():
    client = pymongo.MongoClient(MONGO_URI)
    return client[MONGO_DB]

@st.cache_resource
def get_neo4j():
    return GraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USER, NEO4J_PASSWORD)
    )

if st.button("Refresh Data"):
    st.cache_resource.clear()
    st.rerun()

st.divider()


st.header("MySQL")

try:
    mysql = get_mysql()
    mysql.ping(reconnect=True)

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Vehicle Registry")
        with mysql.cursor() as cursor:
            cursor.execute("SELECT * FROM vehicles ORDER BY car_id;")
            rows = cursor.fetchall()
        st.dataframe(pd.DataFrame(rows), hide_index=True)

    with col2:
        st.subheader("Current Fuel Level per Car")
        with mysql.cursor() as cursor:
            cursor.execute("""
                SELECT f.car_id, v.model,
                       f.fuel_level_pct,
                       f.consumption_rate,
                       f.timestamp
                FROM fuel_logs f
                JOIN vehicles v ON f.car_id = v.car_id
                WHERE f.timestamp = (
                    SELECT MAX(timestamp)
                    FROM fuel_logs
                    WHERE car_id = f.car_id
                )
                ORDER BY f.fuel_level_pct ASC;
            """)
            rows = cursor.fetchall()
        st.dataframe(pd.DataFrame(rows), hide_index=True)

    st.subheader("Average Fuel Consumption per Car")
    with mysql.cursor() as cursor:
        cursor.execute("""
            SELECT car_id,
                   ROUND(AVG(fuel_level_pct), 2)   AS avg_fuel_pct,
                   ROUND(AVG(consumption_rate), 2)  AS avg_consumption_L100km,
                   COUNT(*)                          AS total_readings
            FROM fuel_logs
            GROUP BY car_id
            ORDER BY avg_consumption_L100km DESC;
        """)
        rows = cursor.fetchall()
    st.dataframe(pd.DataFrame(rows), hide_index=True)

except Exception as e:
    st.error(f"MySQL error: {e}")

st.divider()


st.header("MongoDB")

try:
    mongo = get_mongo()

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Collection Counts")
        counts = {
            "Collection": ["location_telemetry", "engine_telemetry"],
            "Total Documents": [
                mongo["location_telemetry"].count_documents({}),
                mongo["engine_telemetry"].count_documents({})
            ]
        }
        st.dataframe(pd.DataFrame(counts), hide_index=True)

    with col2:
        st.subheader("Documents per Car (Location)")
        pipeline = [
            {"$group": {"_id": "$car_id", "total": {"$sum": 1}}},
            {"$sort": {"total": -1}}
        ]
        results = list(mongo["location_telemetry"].aggregate(pipeline))
        rows = [{"car_id": r["_id"], "total_documents": r["total"]} for r in results]
        st.dataframe(pd.DataFrame(rows), hide_index=True)

    st.subheader("Latest Location Reading per Car")
    pipeline = [
        {"$sort": {"timestamp": -1}},
        {"$group": {
            "_id": "$car_id",
            "timestamp": {"$first": "$timestamp"},
            "lat":       {"$first": "$lat"},
            "lon":       {"$first": "$lon"},
            "speed_kmh": {"$first": "$speed_kmh"},
            "heading":   {"$first": "$heading"}
        }},
        {"$sort": {"_id": 1}}
    ]
    results = list(mongo["location_telemetry"].aggregate(pipeline))
    rows = [{
        "car_id":    r["_id"],
        "timestamp": r["timestamp"],
        "lat":       r["lat"],
        "lon":       r["lon"],
        "speed_kmh": r["speed_kmh"],
        "heading":   r["heading"]
    } for r in results]
    st.dataframe(pd.DataFrame(rows), hide_index=True)

except Exception as e:
    st.error(f"MongoDB error: {e}")

st.divider()

st.header("Neo4j")

try:
    neo4j = get_neo4j()

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Average Speed per City Zone")
        with neo4j.session() as session:
            result = session.run("""
                MATCH (c:Car)-[r:PASSED_THROUGH]->(l:Location)-[:BELONGS_TO]->(city:City)
                RETURN city.name AS zone,
                       ROUND(AVG(toFloat(r.speed_kmh)), 2) AS avg_speed
                ORDER BY avg_speed DESC
            """)
            rows = [dict(record) for record in result]
        st.dataframe(pd.DataFrame(rows), hide_index=True)

    with col2:
        st.subheader("Locations Visited per Car")
        with neo4j.session() as session:
            result = session.run("""
                MATCH (c:Car)-[:PASSED_THROUGH]->(l:Location)
                RETURN c.car_id AS car, COUNT(l) AS locations_visited
                ORDER BY locations_visited DESC
            """)
            rows = [dict(record) for record in result]
        st.dataframe(pd.DataFrame(rows), hide_index=True)

    st.subheader("Locations per City Zone")
    with neo4j.session() as session:
        result = session.run("""
            MATCH (l:Location)-[:BELONGS_TO]->(city:City)
            RETURN city.name AS zone, COUNT(l) AS total_locations
            ORDER BY total_locations DESC
        """)
        rows = [dict(record) for record in result]
    st.dataframe(pd.DataFrame(rows), hide_index=True)

except Exception as e:
    st.error(f"Neo4j error: {e}")