import os
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta
import json

# Initialize Flask app
app = Flask(__name__)

# --- Configuration ---
# Generate a random secret key for production, or use a fixed one for development
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'a_very_secret_key_for_dev')

# Database configuration (SQLite for simplicity)
# Creates a 'site.db' file in the instance folder
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False # Disable tracking modifications for performance

# Initialize SQLAlchemy
db = SQLAlchemy(app)

# Make datetime available in all Jinja2 templates
@app.context_processor
def inject_datetime():
    return {'datetime': datetime}

# --- Database Models ---

class Member(db.Model):
    """
    Represents a member in the gym management system.
    Stores member details, membership plan, and status.
    """
    id = db.Column(db.String(50), primary_key=True) # Unique ID for the member
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    membership_plan = db.Column(db.String(50), nullable=False) # e.g., Basic, Premium, VIP, Annual
    start_date = db.Column(db.Date, nullable=False)
    expiry_date = db.Column(db.Date, nullable=False)
    emergency_contact = db.Column(db.String(200), nullable=True)
    join_date = db.Column(db.Date, nullable=False, default=datetime.utcnow)

    def __init__(self, first_name, last_name, email, phone, membership_plan, start_date, emergency_contact=""):
        self.id = self.generate_id()
        self.first_name = first_name
        self.last_name = last_name
        self.email = email
        self.phone = phone
        self.membership_plan = membership_plan
        self.start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        self.expiry_date = self.calculate_expiry_date(self.start_date, membership_plan)
        self.emergency_contact = emergency_contact
        self.join_date = datetime.utcnow().date() # Store as date

    def generate_id(self):
        """Generates a unique ID for the member based on timestamp."""
        return f"MEM{datetime.now().strftime('%Y%m%d%H%M%S%f')}"

    def calculate_expiry_date(self, start_date, plan):
        """Calculates the membership expiry date based on the plan."""
        if plan == 'Basic':
            return start_date + timedelta(days=30)
        elif plan == 'Premium':
            return start_date + timedelta(days=90) # Example: 3 months
        elif plan == 'VIP':
            return start_date + timedelta(days=180) # Example: 6 months
        elif plan == 'Annual':
            return start_date + timedelta(days=365)
        else: # Default to 30 days if plan is unknown
            return start_date + timedelta(days=30)

    def get_status(self):
        """Determines the current status of the membership (active, expiring, expired)."""
        today = datetime.utcnow().date()
        days_until_expiry = (self.expiry_date - today).days

        if days_until_expiry < 0:
            return 'expired'
        elif days_until_expiry <= 7: # Expiring within 7 days
            return 'expiring'
        else:
            return 'active'

    def to_dict(self):
        """Converts the Member object to a dictionary for JSON serialization."""
        return {
            'id': self.id,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'email': self.email,
            'phone': self.phone,
            'membership_plan': self.membership_plan,
            'start_date': self.start_date.strftime('%Y-%m-%d'),
            'expiry_date': self.expiry_date.strftime('%Y-%m-%d'),
            'emergency_contact': self.emergency_contact,
            'join_date': self.join_date.strftime('%Y-%m-%d'),
            'status': self.get_status()
        }

class Activity(db.Model):
    """
    Represents an activity log entry in the system.
    """
    id = db.Column(db.Integer, primary_key=True)
    message = db.Column(db.String(500), nullable=False)
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self):
        """Converts the Activity object to a dictionary for JSON serialization."""
        return {
            'message': self.message,
            'timestamp': self.timestamp.strftime('%Y-%m-%d %H:%M:%S')
        }

def add_activity_log(message):
    """Adds a new activity log entry to the database."""
    activity = Activity(message=message)
    db.session.add(activity)
    db.session.commit()
    # Keep only the last 10 activities for display on dashboard,
    # this is handled when fetching activities for display.

def get_dashboard_stats():
    """Calculates and returns dashboard statistics."""
    total = Member.query.count()
    active = 0
    expiring = 0
    expired = 0

    all_members = Member.query.all()
    for member in all_members:
        status = member.get_status()
        if status == 'active':
            active += 1
        elif status == 'expiring':
            expiring += 1
        else: # expired
            expired += 1

    return {
        'total': total,
        'active': active,
        'expiring': expiring,
        'expired': expired
    }

# --- Routes ---

@app.route('/')
def dashboard():
    """Renders the dashboard page with statistics and recent activities."""
    stats = get_dashboard_stats()
    # Fetch last 10 activities, ordered by timestamp descending
    recent_activities = Activity.query.order_by(Activity.timestamp.desc()).limit(10).all()
    return render_template('dashboard.html', stats=stats, activities=[a.to_dict() for a in recent_activities])

@app.route('/add_member')
def add_member_page():
    """Renders the page for adding a new member."""
    return render_template('add_member.html')

@app.route('/members')
def members_page():
    """Renders the page listing all active and expiring members."""
    # Fetch all members and filter in Python for simplicity, or add more complex queries
    all_members = Member.query.order_by(Member.first_name).all()
    active_members = [m for m in all_members if m.get_status() != 'expired']
    return render_template('members.html', members=active_members)

@app.route('/expired')
def expired_page():
    """Renders the page listing all expired members."""
    all_members = Member.query.order_by(Member.first_name).all()
    expired_members = [m for m in all_members if m.get_status() == 'expired']
    return render_template('expired.html', members=expired_members)

@app.route('/member_details/<member_id>')
def member_details_page(member_id):
    """Renders the page displaying details of a single member."""
    member = Member.query.get_or_404(member_id)
    return render_template('member_details.html', member=member.to_dict())

@app.route('/edit_member/<member_id>')
def edit_member_page(member_id):
    """Renders the page for editing an existing member."""
    member = Member.query.get_or_404(member_id)
    return render_template('edit_member.html', member=member.to_dict())

# --- API Endpoints ---

@app.route('/api/add_member', methods=['POST'])
def api_add_member():
    """API endpoint to add a new member."""
    try:
        data = request.json

        required_fields = ['first_name', 'last_name', 'email', 'phone', 'membership_plan', 'start_date']
        for field in required_fields:
            if not data.get(field):
                return jsonify({'success': False, 'message': f'{field} is required'}), 400

        # Check if email already exists
        if Member.query.filter_by(email=data['email']).first():
            return jsonify({'success': False, 'message': 'Email already exists'}), 400

        member = Member(
            first_name=data['first_name'],
            last_name=data['last_name'],
            email=data['email'],
            phone=data['phone'],
            membership_plan=data['membership_plan'],
            start_date=data['start_date'],
            emergency_contact=data.get('emergency_contact', '')
        )

        db.session.add(member)
        db.session.commit()
        add_activity_log(f"New member added: {member.first_name} {member.last_name} (ID: {member.id})")

        flash('Member added successfully!', 'success')
        return jsonify({'success': True, 'message': 'Member added successfully', 'member': member.to_dict()})

    except Exception as e:
        db.session.rollback() # Rollback in case of error
        flash(f'Error adding member: {str(e)}', 'danger')
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/update_member/<member_id>', methods=['PUT'])
def api_update_member(member_id):
    """API endpoint to update an existing member."""
    try:
        data = request.json
        member = Member.query.get(member_id)

        if not member:
            return jsonify({'success': False, 'message': 'Member not found'}), 404

        # Update member fields
        if 'first_name' in data:
            member.first_name = data['first_name']
        if 'last_name' in data:
            member.last_name = data['last_name']
        if 'email' in data:
            # Check if email already exists for other members
            existing_member = Member.query.filter(Member.email == data['email'], Member.id != member_id).first()
            if existing_member:
                return jsonify({'success': False, 'message': 'Email already exists for another member'}), 400
            member.email = data['email']
        if 'phone' in data:
            member.phone = data['phone']
        if 'membership_plan' in data:
            member.membership_plan = data['membership_plan']
            # Recalculate expiry date if plan changed or start date changed
            member.expiry_date = member.calculate_expiry_date(member.start_date, data['membership_plan'])
        if 'start_date' in data:
            member.start_date = datetime.strptime(data['start_date'], '%Y-%m-%d').date()
            member.expiry_date = member.calculate_expiry_date(member.start_date, member.membership_plan)
        if 'emergency_contact' in data:
            member.emergency_contact = data['emergency_contact']

        db.session.commit()
        add_activity_log(f"Member updated: {member.first_name} {member.last_name} (ID: {member.id})")

        flash('Member updated successfully!', 'success')
        return jsonify({'success': True, 'message': 'Member updated successfully', 'member': member.to_dict()})

    except Exception as e:
        db.session.rollback()
        flash(f'Error updating member: {str(e)}', 'danger')
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/delete_member/<member_id>', methods=['DELETE'])
def api_delete_member(member_id):
    """API endpoint to delete a member."""
    try:
        member = Member.query.get(member_id)
        if not member:
            return jsonify({'success': False, 'message': 'Member not found'}), 404

        db.session.delete(member)
        db.session.commit()
        add_activity_log(f"Member deleted: {member.first_name} {member.last_name} (ID: {member.id})")

        flash('Member deleted successfully!', 'success')
        return jsonify({'success': True, 'message': 'Member deleted successfully'})

    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting member: {str(e)}', 'danger')
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/renew_membership/<member_id>', methods=['POST'])
def api_renew_membership(member_id):
    """API endpoint to renew a member's membership."""
    try:
        member = Member.query.get(member_id)
        if not member:
            return jsonify({'success': False, 'message': 'Member not found'}), 404

        today = datetime.utcnow().date()
        member.start_date = today
        member.expiry_date = member.calculate_expiry_date(today, member.membership_plan)

        db.session.commit()
        add_activity_log(f"Membership renewed for: {member.first_name} {member.last_name} (ID: {member.id})")

        flash('Membership renewed successfully!', 'success')
        return jsonify({'success': True, 'message': 'Membership renewed successfully', 'member': member.to_dict()})

    except Exception as e:
        db.session.rollback()
        flash(f'Error renewing membership: {str(e)}', 'danger')
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/delete_expired', methods=['DELETE'])
def api_delete_expired():
    """API endpoint to delete all expired members."""
    try:
        expired_members = [m for m in Member.query.all() if m.get_status() == 'expired']
        expired_count = len(expired_members)

        for member in expired_members:
            db.session.delete(member)
        db.session.commit()

        add_activity_log(f"Deleted {expired_count} expired members.")

        flash(f'Deleted {expired_count} expired members.', 'info')
        return jsonify({'success': True, 'message': f'Deleted {expired_count} expired members'})

    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting expired members: {str(e)}', 'danger')
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/get_member/<member_id>')
def api_get_member(member_id):
    """API endpoint to get details of a single member."""
    try:
        member = Member.query.get(member_id)
        if not member:
            return jsonify({'success': False, 'message': 'Member not found'}), 404

        return jsonify({'success': True, 'member': member.to_dict()})

    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/dashboard_stats')
def api_dashboard_stats():
    """API endpoint to get dashboard statistics and recent activities."""
    try:
        stats = get_dashboard_stats()
        recent_activities = Activity.query.order_by(Activity.timestamp.desc()).limit(10).all()
        return jsonify({'success': True, 'stats': stats, 'activities': [a.to_dict() for a in recent_activities]})

    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/search_members')
def api_search_members():
    """API endpoint to search members by query and status."""
    try:
        query_text = request.args.get('q', '').lower()
        show_expired = request.args.get('expired', 'false').lower() == 'true'

        filtered_members = []
        all_members = Member.query.order_by(Member.first_name).all()

        for member in all_members:
            if not show_expired and member.get_status() == 'expired':
                continue

            if (query_text in member.first_name.lower() or
                query_text in member.last_name.lower() or
                query_text in member.email.lower() or
                query_text in member.id.lower()):
                filtered_members.append(member.to_dict())

        return jsonify({'success': True, 'members': filtered_members})

    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

# Sample data for testing
def add_sample_data():
    """Adds sample members and activities to the database if it's empty."""
    if Member.query.count() == 0:
        sample_members_data = [
            {"first_name": "John", "last_name": "Doe", "email": "john.doe@example.com", "phone": "555-0101", "membership_plan": "Premium", "start_date": "2024-06-01", "emergency_contact": "Jane Doe - 555-0102"},
            {"first_name": "Jane", "last_name": "Smith", "email": "jane.smith@example.com", "phone": "555-0103", "membership_plan": "Basic", "start_date": "2024-06-15", "emergency_contact": "John Smith - 555-0104"},
            {"first_name": "Mike", "last_name": "Johnson", "email": "mike.johnson@example.com", "phone": "555-0105", "membership_plan": "VIP", "start_date": "2024-05-01", "emergency_contact": "Sarah Johnson - 555-0106"},
            {"first_name": "Sarah", "last_name": "Williams", "email": "sarah.williams@example.com", "phone": "555-0107", "membership_plan": "Annual", "start_date": "2024-01-01", "emergency_contact": "Mike Williams - 555-0108"},
            {"first_name": "David", "last_name": "Brown", "email": "david.brown@example.com", "phone": "555-0109", "membership_plan": "Basic", "start_date": "2024-04-01", "emergency_contact": "Lisa Brown - 555-0110"},
        ]

        for data in sample_members_data:
            member = Member(**data)
            db.session.add(member)
        db.session.commit()
        add_activity_log("Sample member data loaded.")
    else:
        add_activity_log("Database already contains data. Skipping sample data load.")


# --- Main execution ---
if __name__ == '__main__':
    # Create database tables if they don't exist
    with app.app_context():
        db.create_all()
        add_sample_data() # Add sample data after tables are created

    app.run(debug=True, host='0.0.0.0', port=5000)
