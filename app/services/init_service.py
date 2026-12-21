# import os

# from app.db import models
# from app.services.user_service import create_user


# def create_initial_admin(db):

#     admin = db.query(models.User).filter_by(
#         role="superadmin"
#     ).first()

#     if admin:
#         return
# #
#     username = ""
#     password = ""

#     if not password:
#         raise Exception("INITIAL_ADMIN_PASSWORD is missing")

#     create_user(
#         db=db,
#         username=username,
#         password=password,
#         role="superadmin"
#     )

#     return {"Admin":" Admin Created successfully"}