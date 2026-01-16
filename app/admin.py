from flask_admin import Admin, AdminIndexView
from flask_admin.contrib.sqla import ModelView
from flask_login import current_user
from flask import redirect, url_for, request

class SecureModelView(ModelView):
    def is_accessible(self):
        return current_user.is_authenticated

    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('main.login', next=request.url))

class LeadModelView(SecureModelView):
    can_view_details = True  # Enable "View" button to see details
    column_searchable_list = ['full_name', 'phone']
    column_filters = ['status', 'created_at']
    column_list = ['id', 'full_name', 'phone', 'service', 'status', 'created_at']
    form_columns = ['full_name', 'phone', 'service', 'preferred_time', 'status']

    # Show messages in the details view
    column_details_list = ['id', 'full_name', 'phone', 'service', 'preferred_time', 'status', 'created_at', 'messages']

    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('main.login', next=request.url))

class SecureAdminIndexView(AdminIndexView):
    def is_accessible(self):
        return current_user.is_authenticated

    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('main.login', next=request.url))

def setup_admin(app, db):
    from app.models import Lead, Service, Setting, User, ChatMessage
    
    admin = Admin(app, name='Кадастр Бот Админ', template_mode='bootstrap3', index_view=SecureAdminIndexView())
    
    admin.add_view(SecureModelView(Lead, db.session, name='Лиды'))
    admin.add_view(SecureModelView(Service, db.session, name='Услуги'))
    admin.add_view(SecureModelView(Setting, db.session, name='Настройки'))
    admin.add_view(SecureModelView(User, db.session, name='Пользователи'))
    admin.add_view(SecureModelView(ChatMessage, db.session, name='Сообщения'))
