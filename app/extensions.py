"""
Shared Flask extension instances.
Created here (without binding to an app) so we can import them from anywhere
without circular imports. They are initialized with the app in app/__init__.py.
"""
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_marshmallow import Marshmallow
from flask_cors import CORS
from flask_mail import Mail

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()
ma = Marshmallow()
cors = CORS()
mail = Mail()

# Simple in-memory token blacklist (for logout). For production, move to Redis.
jwt_blacklist = set()
