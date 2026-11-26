# entrolytics-flask

Flask middleware for Entrolytics - First-party growth analytics for the edge.

## Features

- 🚀 **Easy Integration** - Flask extension and WSGI middleware
- 📊 **Automatic Page View Tracking** - Track all requests automatically
- 🔍 **Error Tracking** - Automatic error response tracking
- 🎯 **Custom Event Tracking** - Track custom events via `g.entrolytics`
- 🛡️ **Type-Safe** - Full type hints support
- 🐛 **Debug Mode** - Built-in debugging capabilities
- 🔧 **Flexible** - Use as extension or WSGI middleware

## Installation

```bash
pip install entrolytics-flask
```

## Quick Start

### Using Flask Extension (Recommended)

```python
from flask import Flask, g
from entrolytics_flask import Entrolytics

app = Flask(__name__)

# Configure Entrolytics

app.config['ENTROLYTICS_ENDPOINT'] = 'https://entrolytics.dev'
app.config['ENTROLYTICS_API_KEY'] = 'your-api-key'
app.config['ENTROLYTICS_WEBSITE_ID'] = 'your-website-id'
app.config['ENTROLYTICS_DEBUG'] = True  # optional

# Initialize extension

entrolytics = Entrolytics(app)

@app.route('/')
def index():
    return 'Hello World!'

if __name__ == '__main__':
    app.run()
```

### Using WSGI Middleware

```python
from flask import Flask
from entrolytics_flask import EntrolyticsMiddleware

app = Flask(__name__)

# Wrap app with middleware

app.wsgi_app = EntrolyticsMiddleware(
    app.wsgi_app,
    endpoint='https://entrolytics.dev',
    api_key='your-api-key',
    website_id='your-website-id',
    debug=True  # optional

)

@app.route('/')
def index():
    return 'Hello World!'
```

## Configuration

### Flask Extension Config

| Config Key                     | Type | Required | Default | Description                    |
| ------------------------------ | ---- | -------- | ------- | ------------------------------ |
| `ENTROLYTICS_ENDPOINT`         | str  | Yes      | -       | Your Entrolytics endpoint      |
| `ENTROLYTICS_API_KEY`          | str  | Yes      | -       | Your API key                   |
| `ENTROLYTICS_WEBSITE_ID`       | str  | Yes      | -       | Your website ID                |
| `ENTROLYTICS_DEBUG`            | bool | No       | `False` | Enable debug logging           |
| `ENTROLYTICS_TRACK_PAGE_VIEWS` | bool | No       | `True`  | Automatically track page views |
| `ENTROLYTICS_TRACK_ERRORS`     | bool | No       | `True`  | Automatically track errors     |

### WSGI Middleware Parameters

Same as above, but passed as constructor arguments.

## Usage

### Automatic Page View Tracking

Page views are tracked automatically for all requests:

```python
app.config['ENTROLYTICS_TRACK_PAGE_VIEWS'] = True  # enabled by default

```

### Custom Event Tracking

Track custom events using `g.entrolytics`:

```python
from flask import g

@app.route('/api/purchase', methods=['POST'])
def purchase():
    # Process purchase...


    g.entrolytics.track('purchase', {
        'amount': request.json['amount'],
        'product_id': request.json['product_id']
    })

    return {'success': True}
```

### User Identification

Identify users for tracking:

```python
from flask import g

@app.route('/api/login', methods=['POST'])
def login():
    # Authenticate user...


    g.entrolytics.identify(user.id, {
        'email': user.email,
        'name': user.name,
        'plan': user.plan
    })

    return {'success': True}
```

### Manual Page Tracking

Track specific pages manually:

```python
from flask import g

@app.route('/dashboard')
def dashboard():
    g.entrolytics.page('Dashboard', {
        'user_type': current_user.type
    })

    return render_template('dashboard.html')
```

### Error Tracking

Errors (4xx and 5xx responses) are tracked automatically:

```python
app.config['ENTROLYTICS_TRACK_ERRORS'] = True  # enabled by default

@app.route('/not-found')
def not_found():
    abort(404)  # Automatically tracked

```

## Advanced Usage

### With Flask Blueprints

```python
from flask import Blueprint, g

api = Blueprint('api', __name__, url_prefix='/api')

@api.route('/events', methods=['POST'])
def track_event():
    g.entrolytics.track(
        request.json['event'],
        request.json.get('properties', {})
    )
    return {'tracked': True}

app.register_blueprint(api)
```

### With Flask-Login

```python
from flask_login import LoginManager, current_user

login_manager = LoginManager()
login_manager.init_app(app)

@app.before_request
def identify_user():
    if current_user.is_authenticated:
        g.entrolytics.identify(current_user.id, {
            'email': current_user.email,
            'name': current_user.name
        })
```

### With Error Handler

```python
@app.errorhandler(Exception)
def handle_error(error):
    g.entrolytics.track('error', {
        'error_message': str(error),
        'error_type': type(error).__name__,
        'path': request.path
    })

    return {'error': 'Internal Server Error'}, 500
```

### Environment Variables

```python
import os
from flask import Flask
from entrolytics_flask import Entrolytics

app = Flask(__name__)

app.config['ENTROLYTICS_ENDPOINT'] = os.getenv('ENTROLYTICS_ENDPOINT')
app.config['ENTROLYTICS_API_KEY'] = os.getenv('ENTROLYTICS_API_KEY')
app.config['ENTROLYTICS_WEBSITE_ID'] = os.getenv('ENTROLYTICS_WEBSITE_ID')
app.config['ENTROLYTICS_DEBUG'] = os.getenv('FLASK_ENV') == 'development'

entrolytics = Entrolytics(app)
```

### Conditional Tracking

```python
@app.before_request
def skip_internal_routes():
    if request.path.startswith('/internal/'):
        # Skip tracking for internal routes

        g.entrolytics = type('obj', (object,), {
            'track': lambda *args, **kwargs: None,
            'identify': lambda *args, **kwargs: None,
            'page': lambda *args, **kwargs: None
        })()
```

## API Reference

### `g.entrolytics.track(event, properties=None)`

Track a custom event.

**Parameters:**

- `event` (str): Event name
- `properties` (dict, optional): Event properties

**Returns:** None

### `g.entrolytics.identify(user_id, traits=None)`

Identify a user.

**Parameters:**

- `user_id` (str): User ID
- `traits` (dict, optional): User traits

**Returns:** None

### `g.entrolytics.page(name=None, properties=None)`

Track a page view.

**Parameters:**

- `name` (str, optional): Page name
- `properties` (dict, optional): Page properties

**Returns:** None

## Best Practices

1. **Use Environment Variables** - Store credentials in environment variables
2. **Enable Debug Mode in Development** - Set `ENTROLYTICS_DEBUG=True` during development
3. **Track Meaningful Events** - Focus on business-critical events
4. **Add Context** - Include relevant properties with events
5. **Handle Errors Gracefully** - Tracking failures won't crash your app
6. **Use Flask Extension** - Prefer the extension over WSGI middleware for better integration

## Requirements

- Python 3.11+
- Flask 2.0+
- requests 2.28+

## License

MIT
