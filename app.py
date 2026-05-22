from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from datetime import date
from sqlalchemy import func

app = Flask(__name__)

# Подключение к БД
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://postgres:12345678@localhost:5432/expense_tracker'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)

class Category(db.Model):
    __tablename__ = 'categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    type = db.Column(db.String(20), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

class Transaction(db.Model):
    __tablename__ = 'transactions'
    id = db.Column(db.Integer, primary_key=True)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    description = db.Column(db.Text)
    date = db.Column(db.Date, nullable=False, default=date.today)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

# Блок создания таблиц с принтами
with app.app_context():
    print("--- НАЧИНАЮ СОЗДАНИЕ ТАБЛИЦ ---")
    db.create_all()
    print("--- ТАБЛИЦЫ УСПЕШНО СОЗДАНЫ! ---")


# 1. Маршрут для создания пользователя (принимает данные)
@app.route('/api/users', methods=['POST'])
def create_user():
    # Получаем JSON-данные, которые нам прислал клиент
    data = request.get_json()

    # Создаем объект пользователя (пока только в памяти Питона)
    new_user = User(username=data['username'], email=data['email'])

    # Добавляем его в сессию базы данных и сохраняем
    db.session.add(new_user)
    db.session.commit()

    # Возвращаем ответ со статусом 201 (Created)
    return jsonify({"message": "Пользователь успешно создан!", "user_id": new_user.id}), 201


# 2. Маршрут для получения всех пользователей (отдает данные)
@app.route('/api/users', methods=['GET'])
def get_users():
    users = User.query.all()
    result = []
    for u in users:
        result.append({"id": u.id, "username": u.username, "email": u.email})
    return jsonify(result)


# Маршрут для добавления новой категории
@app.route('/api/categories', methods=['POST'])
def create_category():
    data = request.get_json()

    # Создаем категорию, обязательно передавая user_id для связи таблиц
    new_category = Category(
        name=data['name'],
        type=data['type'],
        user_id=data['user_id']
    )

    db.session.add(new_category)
    db.session.commit()

    return jsonify({"message": "Категория успешно добавлена!", "category_id": new_category.id}), 201


# Маршрут для добавления транзакции (расхода/дохода)
@app.route('/api/transactions', methods=['POST'])
def create_transaction():
    data = request.get_json()

    # Создаем транзакцию, связывая её и с пользователем, и с категорией
    new_transaction = Transaction(
        amount=data['amount'],
        description=data.get('description', ''),  # get() используем на случай, если описание не передали
        category_id=data['category_id'],
        user_id=data['user_id']
        # Поле date заполнится автоматически сегодняшним днем, как мы указали в модели
    )

    db.session.add(new_transaction)
    db.session.commit()

    return jsonify({
        "message": "Транзакция успешно добавлена!",
        "transaction_id": new_transaction.id
    }), 201


# Маршрут для получения транзакций (с возможностью фильтрации)
@app.route('/api/transactions', methods=['GET'])
def get_transactions():
    # Проверяем, передал ли клиент параметр user_id в ссылке
    user_id = request.args.get('user_id')

    if user_id:
        # Если передал, просим базу отфильтровать записи (WHERE user_id = ...)
        transactions = Transaction.query.filter_by(user_id=user_id).all()
    else:
        # Если не передал, отдаем все транзакции как раньше
        transactions = Transaction.query.all()

    result = []
    for t in transactions:
        result.append({
            "id": t.id,
            "amount": float(t.amount),
            "description": t.description,
            "date": t.date.strftime('%Y-%m-%d'),
            "category_id": t.category_id,
            "user_id": t.user_id
        })

    return jsonify(result)


# Маршрут для удаления конкретной транзакции по её ID
@app.route('/api/transactions/<int:transaction_id>', methods=['DELETE'])
def delete_transaction(transaction_id):
    # Ищем транзакцию в базе по первичному ключу (ID)
    transaction = db.session.get(Transaction, transaction_id)

    # Если такой транзакции нет, возвращаем ошибку 404 Not Found
    if not transaction:
        return jsonify({"error": "Транзакция не найдена"}), 404

    # Если нашли — удаляем и сохраняем изменения
    db.session.delete(transaction)
    db.session.commit()

    return jsonify({"message": "Транзакция успешно удалена!"})

@app.route('/api/statistics', methods=['GET'])
def get_statistics():
    user_id = request.args.get('user_id')

    if not user_id:
        return jsonify({'error': 'Пожалуйста, передайте user_id'}), 400

    stats = (db.session.query(
        Category.name,
        func.sum(Transaction.amount).label('total_amount')
    ).join(Transaction, Category.id == Transaction.category_id)
             .filter(Transaction.user_id == user_id)
             .group_by(Category.name).all())

    result = []
    for stat in stats:
        result.append({
            'category': stat.name,
            'total': float(stat.total_amount)
        })

    return jsonify(result)


@app.route('/api/statistics/types', methods=['GET'])
def get_type_statistics():
    user_id = request.args.get('user_id')

    if not user_id:
        return jsonify({'error': 'Пожалуйста, передайте user_id'}), 400

    stats = (db.session.query(
        Category.type,
        func.sum(Transaction.amount).label('total_amount')
    ).join(Transaction, Category.id == Transaction.category_id)
            .filter(Transaction.user_id == user_id)
            .group_by(Category.type).all())

    result = []
    for stat in stats:
        result.append({
            'type': stat.type,
            'total': float(stat.total_amount)
        })

    return jsonify(result)


if __name__ == '__main__':
    app.run(debug=True, port=5001)