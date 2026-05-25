from common.database import ChatHistoryDatabase


db=ChatHistoryDatabase()


def get_report():
    data=db.execute("SELECT * FROM chat_history;")
    return data



if __name__ == "__main__":
    data=get_report()
    print(data)