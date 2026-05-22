from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, Numeric, Text, Date, func
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from datetime import date
from pydantic import BaseModel
# 1. Подключение к БД (твои данные от PostgreSQL)
SQLALCHEMY_DATABASE_URL = "postgresql://postgres:12345678@localhost:5432/expense_tracker"
engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# 2. Наша таблица пользователей (синтаксис чистого SQLAlchemy)
class User(Base):
    __tablename__ = 'users'
    # Обрати внимание: во Flask было db.Column, а здесь просто Column
    id = Column(Integer, primary_key=True)
    username = Column(String(50), nullable=False)
    email = Column(String(120), unique=True, nullable=False)

class Category(Base):
    __tablename__ = 'categories'
    id = Column(Integer, primary_key=True)
    name = Column(String(50), nullable=False)
    type = Column(String(20), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)

class Transaction(Base):
    __tablename__ = 'transactions'
    id = Column(Integer, primary_key=True)
    amount = Column(Numeric(10, 2), nullable=False)
    description = Column(Text)
    date = Column(Date, nullable=False, default=date.today())
    category_id = Column(Integer, ForeignKey('categories.id'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)


app = FastAPI(title="Expense Tracker API")


# 3. Функция, которая открывает и закрывает сессию БД для каждого запроса клиента
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# 4. Наш первый перенесенный маршрут (GET-запрос)
@app.get("/api/users")
def get_users(db: Session = Depends(get_db)):
    # Логика 1 в 1 как во Flask!
    users = db.query(User).all()

    result = []
    for u in users:
        result.append({"id": u.id, "username": u.username, "email": u.email})

    return result

class UserCreate(BaseModel):
    username: str
    email: str


class CategoryCreate(BaseModel):
    name: str
    type: str
    user_id: int


class TransactionCreate(BaseModel):
    amount: float
    description: str | None = None
    category_id: int
    user_id: int

@app.post('/api/users', status_code=201)
def create_user(user_data: UserCreate, db: Session = Depends(get_db)):
    new_user = User(username=user_data.username, email=user_data.email)

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {'message': 'Пользователь, успешно создан!', 'user_id': new_user.id}


@app.post('/api/categories', status_code=201)
def create_category(category_data: CategoryCreate, db: Session = Depends(get_db)):
    new_category = Category(
        name=category_data.name,
        type=category_data.type,
        user_id=category_data.user_id
    )
    db.add(new_category)
    db.commit()
    db.refresh(new_category)

    return {'message': "Категория успешно добавлена!", "category_id": new_category.id}


@app.post('/api/transactions', status_code=201)
def create_transaction(tx_data: TransactionCreate, db: Session = Depends(get_db)):
    new_transaction = Transaction(
        amount=tx_data.amount,
        description=tx_data.description,
        category_id=tx_data.category_id,
        user_id=tx_data.user_id
    )
    db.add(new_transaction)
    db.commit()
    db.refresh(new_transaction)

    return {"message": "Транзакция успешно добавлена!", "transaction_id": new_transaction.id}


@app.get('/api/transactions')
def get_transactions(user_id: int | None = None, db: Session = Depends(get_db)):
    if user_id:
        transactions = db.query(Transaction).filter(Transaction.user_id == user_id).all()
    else:
        transactions = db.query(Transaction).all()

    return transactions


# Маршрут для удаления транзакции (ID передаем прямо в пути)
@app.delete("/api/transactions/{transaction_id}")
def delete_transaction(transaction_id: int, db: Session = Depends(get_db)):
    # Ищем транзакцию. Метод .first() берет первую найденную запись (или None)
    transaction = db.query(Transaction).filter(Transaction.id == transaction_id).first()

    # Если транзакции нет — элегантно выбрасываем ошибку 404
    if not transaction:
        raise HTTPException(status_code=404, detail="Транзакция не найдена")

    db.delete(transaction)
    db.commit()

    return {"message": "Транзакция успешно удалена!"}


@app.get('/api/statistics/types')
def get_types_statistics(user_id: int, db: Session = Depends(get_db)):
    stats = db.query(
        Category.type,
        func.sum(Transaction.amount).label('total_amount')
    ).join(
        Transaction,
        Category.id == Transaction.category_id
    ).filter(
        Transaction.user_id == user_id
    ).group_by(
        Category.type
    ).all()

    result = []

    for stat in stats:
        result.append({
            'type': stat.type,
            'total': float(stat.total_amount) if stat.total_amount else 0.0
        })

    return result