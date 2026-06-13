import os
from flask import Flask, render_template, redirect, url_for, request, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'super_tajny_klic_zmen_me'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///databaze.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ==========================================
# DEFINICE DATABÁZOVÝCH TABULEK (MODELY)
# ==========================================

class Uzivatel(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    jmeno = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    heslo = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='zakaznik')  # 'zakaznik' nebo 'admin'

class Hriste(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nazev = db.Column(db.String(100), nullable=False)
    popis = db.Column(db.String(200))

class Rezervace(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    uzivatel_id = db.Column(db.Integer, db.ForeignKey('uzivatel.id'), nullable=False)
    hriste_id = db.Column(db.Integer, db.ForeignKey('hriste.id'), nullable=False)
    datum = db.Column(db.String(20), nullable=False)  # Formát YYYY-MM-DD
    cas = db.Column(db.String(10), nullable=False)    # Např. "14:00 - 15:00"
    stav = db.Column(db.String(20), default='Čeká na schválení') # 'Čeká na schválení' / 'Schváleno'

    # Vztahy pro snazší výpis v HTML
    uzivatel = db.relationship('Uzivatel', backref=db.backref('rezervace', lazy=True))
    hriste = db.relationship('Hriste', backref=db.backref('rezervace', lazy=True))

# ==========================================
# ROUTY (STRÁNKY A LOGIKA)
# ==========================================

@app.route('/')
def index():
    if 'uzivatel_id' not in session:
        return redirect(url_for('login'))
    
    hriste_seznam = Hriste.query.all()
    vsechny_rezervace = Rezervace.query.all()
    moje_rezervace = Rezervace.query.filter_by(uzivatel_id=session['uzivatel_id']).all()
    
    # Seznam dostupných časových slotů pro zjednodušení
    casy = ["09:00 - 10:00", "10:00 - 11:00", "11:00 - 12:00", "14:00 - 15:00", "15:00 - 16:00", "16:00 - 17:00", "17:00 - 18:00"]
    
    return render_template('index.html', hriste_seznam=hriste_seznam, moje_rezervace=moje_rezervace, vsechny_rezervace=vsechny_rezervace, casy=casy)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        jmeno = request.form['jmeno']
        email = request.form['email']
        heslo = request.form['heslo']
        role = request.form['role'] # V reálné aplikaci by si uživatel nemohl vybrat roli 'admin', ale pro testování ve škole je to ideální
        
        existuje = Uzivatel.query.filter_by(email=email).first()
        if existuje:
            flash('Tento email už je zaregistrovaný!', 'danger')
            return redirect(url_for('register'))
        
        nove_heslo = generate_password_hash(heslo, method='pbkdf2:sha256')
        novy_uzivatel = Uzivatel(jmeno=jmeno, email=email, heslo=nove_heslo, role=role)
        db.session.add(novy_uzivatel)
        db.session.commit()
        
        flash('Registrace úspěšná! Nyní se můžeš přihlásit.', 'success')
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        heslo = request.form['heslo']
        
        uzivatel = Uzivatel.query.filter_by(email=email).first()
        if uzivatel and check_password_hash(uzivatel.heslo, heslo):
            session['uzivatel_id'] = uzivatel.id
            session['jmeno'] = uzivatel.jmeno
            session['role'] = uzivatel.role
            flash(f'Vítej zpět, {uzivatel.jmeno}!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Nesprávný email nebo heslo!', 'danger')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Byl jsi odhlášen.', 'info')
    return redirect(url_for('login'))

# ZÁKAZNÍK: Vytvoření rezervace
@app.route('/rezervovat', methods=['POST'])
def rezervovat():
    if 'uzivatel_id' not in session:
        return redirect(url_for('login'))
        
    hriste_id = request.form['hriste_id']
    datum = request.form['datum']
    cas = request.form['cas']
    
    # Kontrola, zda už na toto hřiště, datum a čas neexistuje Schválená nebo Čekající rezervace
    obsazeno = Rezervace.query.filter_by(hriste_id=hriste_id, datum=datum, cas=cas).first()
    if obsazeno:
        flash('Tento termín je již obsazený nebo čeká na schválení!', 'warning')
        return redirect(url_for('index'))
        
    nova_rezervace = Rezervace(uzivatel_id=session['uzivatel_id'], hriste_id=hriste_id, datum=datum, cas=cas)
    db.session.add(nova_rezervace)
    db.session.commit()
    
    flash('Rezervace byla odeslána ke schválení administrátorovi.', 'success')
    return redirect(url_for('index'))

# ADMINISTRÁTOR: Správa rezervací
@app.route('/admin')
def admin():
    if 'uzivatel_id' not in session or session.get('role') != 'admin':
        flash('Nemáš oprávnění pro přístup do administrace!', 'danger')
        return redirect(url_for('index'))
        
    vsechny_rezervace = Rezervace.query.all()
    return render_template('admin.html', rezervace=vsechny_rezervace)

@app.route('/admin/schvalit/<int:id>')
def schvalit_rezervaci(id):
    if session.get('role') != 'admin': return redirect(url_for('index'))
    rezervace = Rezervace.query.get_or_404(id)
    rezervace.stav = 'Schváleno'
    db.session.commit()
    flash('Rezervace byla schválena.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/zrusit/<int:id>')
def zrusit_rezervaci(id):
    if session.get('role') != 'admin': return redirect(url_for('index'))
    rezervace = Rezervace.query.get_or_404(id)
    db.session.delete(rezervace)
    db.session.commit()
    flash('Rezervace byla smazána/zamítnuta.', 'info')
    return redirect(url_for('admin'))

# Inicializace databáze a testovacích dat při prvním spuštění
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Vytvoříme ukázková hřiště, pokud v databázi ještě žádná nejsou
        if not Hriste.query.first():
            h1 = Hriste(nazev="Hlavní hřiště (Přírodní tráva)", popis="Kvalitní přírodní pažit s osvětlením.")
            h2 = Hriste(nazev="Malá umělka", popis="Umělá tráva třetí generace, ideální pro malý fotbal (5+1).")
            db.session.add_all([h1, h2])
            db.session.commit()
            print("Základní hřiště byla vytvořena v DB.")
            
    app.run(debug=True)
