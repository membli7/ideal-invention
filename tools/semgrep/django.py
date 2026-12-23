from django.views.decorators.csrf import csrf_exempt

# ruleid: django-production-debug
DEBUG = True

# ok: django-production-debug
DEBUG = False


# ruleid: django-csrf-exemption
@csrf_exempt
def unchecked(request):
    return None


# ok: django-csrf-exemption
def checked(request):
    return None


def queries(cursor, query, params):
    # ruleid: django-constructed-sql
    cursor.execute(f"SELECT {query}")
    # ruleid: django-constructed-sql
    cursor.execute("SELECT " + query)
    # ok: django-constructed-sql
    cursor.execute("SELECT %s", params)
