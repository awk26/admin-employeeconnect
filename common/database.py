import os
import json
import pymysql
from dbutils.pooled_db import PooledDB
from dotenv import load_dotenv
from common.logs import log

load_dotenv()

class ChatHistoryDatabase:
    __raw_connection = None
    
    def __init__(self):
        self.host = os.getenv("HOST_JIA")
        self.username = os.getenv("USER_JIA")
        self.password = os.getenv("PASSWORD_JIA")
        self.port = int(os.getenv("PORT_JIA")) # ensure port is int
        self.db_name = os.getenv("DB_NAME_JIA")
        
       

        ChatHistoryDatabase.__raw_connection = PooledDB(
            creator=pymysql,
            host=self.host,
            user=self.username,
            password=self.password,
            database=self.db_name,
            port=self.port,
            autocommit=True,
            maxconnections=5
        )

    def execute(self, query, args=None):
        connection = None
        try:
            connection = ChatHistoryDatabase.__raw_connection.connection()
            with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                if isinstance(args, dict):
                    args = tuple(args.values())  # convert dict to tuple
                cursor.execute(query, args)
                result = cursor.fetchall()
            return result
        except Exception as e:
            log(f"Exception occurred in execute(): {e}")
            return []
        finally:
            if connection:
                connection.close()

