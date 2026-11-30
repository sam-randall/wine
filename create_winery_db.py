#!/usr/bin/env python3
"""Create and seed a realistic, fictional winery tasting-room SQLite database.

Usage:
  python create_winery_db.py
  python create_winery_db.py --db /path/to/winery.db --reset
All records are fictional. Dates are anchored to the local day on execution.
"""
import argparse
import json
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo('America/Los_Angeles')
SCHEMA = r"""
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS guests (guest_id INTEGER PRIMARY KEY, first_name TEXT NOT NULL, last_name TEXT NOT NULL, email TEXT, phone TEXT, birth_date TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS guest_contact_records (contact_id INTEGER PRIMARY KEY, guest_id INTEGER NOT NULL REFERENCES guests(guest_id), source_system TEXT NOT NULL, email TEXT, is_verified INTEGER NOT NULL DEFAULT 0 CHECK(is_verified IN (0,1)), last_seen_at TEXT, UNIQUE(guest_id,source_system,email));
CREATE TABLE IF NOT EXISTS reservations (reservation_id INTEGER PRIMARY KEY, primary_guest_id INTEGER NOT NULL REFERENCES guests(guest_id), external_reservation_id TEXT, source_system TEXT NOT NULL, reservation_start TEXT NOT NULL, reservation_end TEXT NOT NULL, party_size INTEGER NOT NULL CHECK(party_size>0), seating_area TEXT NOT NULL CHECK(seating_area IN ('indoor','outdoor','patio')), status TEXT NOT NULL CHECK(status IN ('booked','seated','completed','cancelled','no_show')), reservation_type TEXT NOT NULL, special_occasion TEXT, guest_message TEXT, staff_notes TEXT, updated_at TEXT NOT NULL, UNIQUE(source_system,external_reservation_id));
CREATE TABLE IF NOT EXISTS reservation_guests (reservation_id INTEGER NOT NULL REFERENCES reservations(reservation_id), guest_id INTEGER NOT NULL REFERENCES guests(guest_id), is_primary INTEGER NOT NULL DEFAULT 0 CHECK(is_primary IN (0,1)), PRIMARY KEY(reservation_id,guest_id));
CREATE TABLE IF NOT EXISTS dining_tables (table_id INTEGER PRIMARY KEY, table_name TEXT NOT NULL UNIQUE, capacity INTEGER NOT NULL CHECK(capacity>0), seating_area TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS reservation_tables (reservation_id INTEGER NOT NULL REFERENCES reservations(reservation_id), table_id INTEGER NOT NULL REFERENCES dining_tables(table_id), PRIMARY KEY(reservation_id,table_id));
CREATE TABLE IF NOT EXISTS visits (visit_id INTEGER PRIMARY KEY, guest_id INTEGER NOT NULL REFERENCES guests(guest_id), reservation_id INTEGER REFERENCES reservations(reservation_id), arrival_time TEXT NOT NULL, departure_time TEXT, visit_status TEXT NOT NULL, experience_type TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS club_memberships (membership_id INTEGER PRIMARY KEY, guest_id INTEGER NOT NULL REFERENCES guests(guest_id), club_tier TEXT NOT NULL, status TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT, benefits TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS wines (wine_id INTEGER PRIMARY KEY, wine_name TEXT NOT NULL, vintage INTEGER NOT NULL, varietal TEXT NOT NULL, wine_style TEXT NOT NULL, appellation TEXT, alcohol_pct REAL, tasting_notes TEXT, UNIQUE(wine_name,vintage));
CREATE TABLE IF NOT EXISTS products (product_id INTEGER PRIMARY KEY, sku TEXT NOT NULL UNIQUE, product_name TEXT NOT NULL, category TEXT NOT NULL, wine_id INTEGER REFERENCES wines(wine_id), unit_price REAL NOT NULL CHECK(unit_price>=0), is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS orders (order_id INTEGER PRIMARY KEY, guest_id INTEGER NOT NULL REFERENCES guests(guest_id), visit_id INTEGER REFERENCES visits(visit_id), external_order_id TEXT, order_datetime TEXT NOT NULL, order_type TEXT NOT NULL, status TEXT NOT NULL, subtotal REAL NOT NULL DEFAULT 0, tax_amount REAL NOT NULL DEFAULT 0, total_amount REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS order_items (order_item_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id), product_id INTEGER NOT NULL REFERENCES products(product_id), quantity REAL NOT NULL CHECK(quantity>0), unit_price REAL NOT NULL, line_total REAL NOT NULL, notes TEXT);
CREATE TABLE IF NOT EXISTS payments (payment_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id), amount REAL NOT NULL, payment_method TEXT NOT NULL, payment_status TEXT NOT NULL, paid_at TEXT);
CREATE TABLE IF NOT EXISTS club_orders (club_order_id INTEGER PRIMARY KEY, membership_id INTEGER NOT NULL REFERENCES club_memberships(membership_id), order_id INTEGER NOT NULL REFERENCES orders(order_id), release_date TEXT NOT NULL, scheduled_pickup_date TEXT, pickup_status TEXT NOT NULL, picked_up_at TEXT);
CREATE TABLE IF NOT EXISTS inventory_locations (location_id INTEGER PRIMARY KEY, location_name TEXT NOT NULL UNIQUE, location_type TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inventory (inventory_id INTEGER PRIMARY KEY, wine_id INTEGER NOT NULL REFERENCES wines(wine_id), location_id INTEGER NOT NULL REFERENCES inventory_locations(location_id), bottles_on_hand INTEGER NOT NULL CHECK(bottles_on_hand>=0), bottles_reserved INTEGER NOT NULL DEFAULT 0 CHECK(bottles_reserved>=0), updated_at TEXT NOT NULL, UNIQUE(wine_id,location_id));
CREATE TABLE IF NOT EXISTS complimentary_wine_rules (rule_id INTEGER PRIMARY KEY, wine_id INTEGER NOT NULL REFERENCES wines(wine_id), club_tier TEXT, max_glasses INTEGER NOT NULL CHECK(max_glasses>0), valid_from TEXT NOT NULL, valid_until TEXT, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS wine_pours (pour_id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visits(visit_id), wine_id INTEGER NOT NULL REFERENCES wines(wine_id), poured_at TEXT NOT NULL, volume_ml REAL NOT NULL, is_complimentary INTEGER NOT NULL DEFAULT 0, reason TEXT);
CREATE TABLE IF NOT EXISTS guest_preferences (preference_id INTEGER PRIMARY KEY, guest_id INTEGER NOT NULL REFERENCES guests(guest_id), wine_id INTEGER REFERENCES wines(wine_id), preference_type TEXT NOT NULL CHECK(preference_type IN ('like','dislike','neutral')), intensity INTEGER CHECK(intensity BETWEEN 1 AND 5), comment TEXT, visit_id INTEGER REFERENCES visits(visit_id), recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS guest_notes (note_id INTEGER PRIMARY KEY, guest_id INTEGER NOT NULL REFERENCES guests(guest_id), visit_id INTEGER REFERENCES visits(visit_id), note_type TEXT NOT NULL, note_text TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (event_id INTEGER PRIMARY KEY, organizer_guest_id INTEGER NOT NULL REFERENCES guests(guest_id), event_type TEXT NOT NULL, event_start TEXT NOT NULL, event_end TEXT NOT NULL, expected_guests INTEGER NOT NULL, status TEXT NOT NULL, special_requests TEXT);
CREATE TABLE IF NOT EXISTS staff (staff_id INTEGER PRIMARY KEY, first_name TEXT NOT NULL, last_name TEXT NOT NULL, role TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS staff_shifts (shift_id INTEGER PRIMARY KEY, staff_id INTEGER NOT NULL REFERENCES staff(staff_id), shift_start TEXT NOT NULL, shift_end TEXT NOT NULL, role_assigned TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daily_operations (operation_date TEXT PRIMARY KEY, total_reservations INTEGER NOT NULL, total_guests INTEGER NOT NULL, walk_in_guests INTEGER NOT NULL, staff_hours REAL NOT NULL, total_revenue REAL NOT NULL, weather_condition TEXT);
CREATE TABLE IF NOT EXISTS weather_forecasts (forecast_id INTEGER PRIMARY KEY, forecast_date TEXT NOT NULL, issued_at TEXT NOT NULL, high_temp_c REAL, precipitation_probability REAL, weather_condition TEXT);
CREATE TABLE IF NOT EXISTS holiday_calendar (holiday_date TEXT PRIMARY KEY, holiday_name TEXT NOT NULL, holiday_type TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS staffing_rules (rule_id INTEGER PRIMARY KEY, role TEXT NOT NULL, guests_per_staff REAL NOT NULL, minimum_staff INTEGER NOT NULL, effective_from TEXT NOT NULL, effective_until TEXT);
CREATE TABLE IF NOT EXISTS vineyard_blocks (block_id INTEGER PRIMARY KEY, block_name TEXT NOT NULL UNIQUE, elevation_m REAL, slope_aspect TEXT, soil_type TEXT, microclimate_notes TEXT, viticulture_notes TEXT);
CREATE TABLE IF NOT EXISTS wine_production (production_id INTEGER PRIMARY KEY, wine_id INTEGER NOT NULL REFERENCES wines(wine_id), harvest_date TEXT, harvest_brix REAL, fermentation_method TEXT, maceration_hours REAL, malolactic_status TEXT, fermentation_notes TEXT);
CREATE TABLE IF NOT EXISTS wine_aging (aging_id INTEGER PRIMARY KEY, wine_id INTEGER NOT NULL REFERENCES wines(wine_id), aging_months REAL, vessel_type TEXT, new_oak_pct REAL, used_oak_pct REAL, aging_notes TEXT, CHECK(new_oak_pct IS NULL OR new_oak_pct BETWEEN 0 AND 100), CHECK(used_oak_pct IS NULL OR used_oak_pct BETWEEN 0 AND 100));
CREATE TABLE IF NOT EXISTS wine_vineyard_sources (wine_id INTEGER NOT NULL REFERENCES wines(wine_id), block_id INTEGER NOT NULL REFERENCES vineyard_blocks(block_id), fruit_percentage REAL NOT NULL CHECK(fruit_percentage BETWEEN 0 AND 100), PRIMARY KEY(wine_id,block_id));
CREATE TABLE IF NOT EXISTS wine_technical_notes (technical_note_id INTEGER PRIMARY KEY, wine_id INTEGER NOT NULL REFERENCES wines(wine_id), topic TEXT NOT NULL, question TEXT NOT NULL, explanation TEXT NOT NULL, source_document TEXT, verified_at TEXT);
CREATE TABLE IF NOT EXISTS wine_knowledge_base (knowledge_id INTEGER PRIMARY KEY, topic TEXT NOT NULL, question TEXT NOT NULL, short_answer TEXT NOT NULL, technical_answer TEXT NOT NULL, source_reference TEXT, last_reviewed TEXT);
CREATE TABLE IF NOT EXISTS external_system_links (link_id INTEGER PRIMARY KEY, entity_type TEXT NOT NULL, internal_entity_id INTEGER NOT NULL, source_system TEXT NOT NULL, external_entity_id TEXT NOT NULL, last_synced_at TEXT, UNIQUE(source_system,entity_type,external_entity_id));
CREATE TABLE IF NOT EXISTS integration_events (event_id INTEGER PRIMARY KEY, source_system TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id INTEGER, operation TEXT NOT NULL, status TEXT NOT NULL, request_payload TEXT, response_payload TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_reservations_start ON reservations(reservation_start);
CREATE INDEX IF NOT EXISTS idx_orders_guest ON orders(guest_id);
CREATE INDEX IF NOT EXISTS idx_visits_guest ON visits(guest_id);
CREATE INDEX IF NOT EXISTS idx_club_guest ON club_memberships(guest_id);
CREATE INDEX IF NOT EXISTS idx_preferences_guest ON guest_preferences(guest_id);
"""

def seed(conn, today):
    rng = random.Random(42)
    cur = conn.cursor()
    now = datetime.now(TZ).isoformat(timespec='seconds')
    day = today.isoformat()
    def ts(d, hh, mm=0): return f'{d.isoformat()}T{hh:02}:{mm:02}:00-08:00' if d.month in (11,12,1,2) else f'{d.isoformat()}T{hh:02}:{mm:02}:00-07:00'
    def insert(table, cols, rows):
        q = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})"
        cur.executemany(q, rows)
    people = [('Randall','randall@example.test'),('Girard','girard@example.test'),('Benssy','benssy@example.test'),('Morgan','morgan@example.test'),('Chen','chen@example.test'),('Patel','patel@example.test'),('Davis','davis@example.test'),('Reed','reed@example.test'),('Lopez','lopez@example.test'),('Kim','kim@example.test'),('Taylor','taylor@example.test'),('Wilson','wilson@example.test')]
    first = ['Alex','Camille','Jordan','Riley','Avery','Sam','Casey','Jamie','Morgan','Taylor','Quinn','Drew']
    insert('guests',['guest_id','first_name','last_name','email','phone','birth_date','created_at'],[(i,first[i-1],last,email,f'+1-650-555-{1000+i}',f'{1970+i%25}-05-12',now) for i,(last,email) in enumerate(people,1)])
    insert('guest_contact_records',['guest_id','source_system','email','is_verified','last_seen_at'],[(i,'CRM',email,1,now) for i,(_,email) in enumerate(people,1)]+[(i,'Resy',('different+'+email if i==5 else email),0,now) for i,(_,email) in enumerate(people[:8],1)])
    insert('dining_tables',['table_name','capacity','seating_area','is_active'],[(f'P{i}',4 if i<4 else 6,'outdoor',1) for i in range(1,6)]+[(f'I{i}',4 if i<4 else 8,'indoor',1) for i in range(1,6)])
    reservations = [
      (1,1,'Resy',ts(today,13),5,'outdoor','booked','tasting','Anniversary','We are celebrating together.'),
      (2,2,'Resy',ts(today,15),2,'indoor','booked','tasting',None,'Interested in Merlot.'),
      (3,3,'Tock',ts(today,14),2,'outdoor','booked','tasting',None,'First time trying the club.'),
      (4,4,'Resy',ts(today,12),4,'outdoor','booked','tasting','Birthday','Could we have a shaded table?'),
      (5,5,'Resy',ts(today,14),3,'indoor','booked','tasting',None,'Prefer quieter seating.'),
      (6,6,'Tock',ts(today,16),2,'outdoor','booked','tasting',None,'Wine club pickup please.'),
      (7,7,'Resy',ts(today,13),2,'indoor','booked','tasting',None,None),
      (8,8,'Resy',ts(today,15),4,'outdoor','booked','tasting','Engagement','Celebrating our engagement.'),
      (9,9,'Resy',ts(today+timedelta(days=1),13),2,'indoor','booked','tasting',None,None),
      (10,10,'Resy',ts(today-timedelta(days=14),13),2,'outdoor','completed','tasting',None,None),
      (11,2,'Tock',ts(today-timedelta(days=30),15),2,'indoor','completed','tasting',None,None),
      (12,3,'Tock',ts(today-timedelta(days=21),14),2,'outdoor','completed','tasting',None,None),
      (13,11,'Resy',ts(today,16),2,'indoor','booked','tasting',None,None),
      (14,12,'Resy',ts(today,12),3,'outdoor','booked','tasting',None,None),
    ]
    insert('reservations',['reservation_id','primary_guest_id','source_system','external_reservation_id','reservation_start','reservation_end','party_size','seating_area','status','reservation_type','special_occasion','guest_message','staff_notes','updated_at'],[(rid,gid,src,f'DEMO-{src}-{rid}',start,ts(date.fromisoformat(start[:10]),min(int(start[11:13])+2,20)),size,area,status,typ,occasion,msg,None,now) for rid,gid,src,start,size,area,status,typ,occasion,msg in reservations])
    insert('reservation_guests',['reservation_id','guest_id','is_primary'],[(r[0],r[1],1) for r in reservations])
    insert('reservation_tables',['reservation_id','table_id'],[(1,4),(2,6),(3,5),(4,1),(5,7),(6,2),(7,8),(8,3),(9,6),(10,1),(11,7),(12,2),(13,9),(14,4)])
    insert('visits',['visit_id','guest_id','reservation_id','arrival_time','departure_time','visit_status','experience_type'],[(1,10,10,ts(today-timedelta(days=14),13),ts(today-timedelta(days=14),15),'completed','tasting'),(2,2,11,ts(today-timedelta(days=30),15),ts(today-timedelta(days=30),17),'completed','tasting'),(3,3,12,ts(today-timedelta(days=21),14),ts(today-timedelta(days=21),16),'completed','tasting')])
    insert('club_memberships',['membership_id','guest_id','club_tier','status','start_date','end_date','benefits'],[(1,1,'Reserve','active',(today-timedelta(days=500)).isoformat(),None,json.dumps({'complimentary_glasses':2})),(2,4,'Classic','active',(today-timedelta(days=300)).isoformat(),None,'{}'),(3,6,'Reserve','active',(today-timedelta(days=200)).isoformat(),None,'{}'),(4,8,'Classic','active',(today-timedelta(days=100)).isoformat(),None,'{}'),(5,9,'Classic','paused',(today-timedelta(days=100)).isoformat(),None,'{}'),(6,10,'Reserve','active',(today-timedelta(days=300)).isoformat(),None,'{}')])
    wines=[('Cabernet Sauvignon Estate',2022,'Cabernet Sauvignon','red',14.5),('Rosalee Rosé',2025,'Pinot Noir','rosé',12.8),('Samsun Orange',2024,'White blend','orange',12.9),('Pinot Noir Razorback',2022,'Pinot Noir','red',14.7),('Pinot Noir Rapley Trail',2022,'Pinot Noir','red',13.8),('Chardonnay Langley Hill',2023,'Chardonnay','white',13.5),('Merlot Estate',2022,'Merlot','red',14.1),('Merlot Reserve',2021,'Merlot','red',14.3),('Sauvignon Blanc',2024,'Sauvignon Blanc','white',12.7)]
    insert('wines',['wine_name','vintage','varietal','wine_style','appellation','alcohol_pct','tasting_notes'],[(name,year,var,style,'Santa Cruz Mountains (fictional demo designation)',abv,'Illustrative tasting note; not verified winery information.') for name,year,var,style,abv in wines])
    prods=[('FALL-FLT','Fall tasting flight','tasting',None,35),('BOR-FLT','Bordeaux tasting flight','tasting',None,42),('SAM-GLS','Glass of Samsun','glass',3,18),('CHEESE-BOX','Cheese & charcuterie box','food',None,28),('CRACKERS','Crackers','food',None,7),('TRUFFLE','Truffle cheese','food',None,14),('SALAMI','Salami','food',None,12),('CAB-BTL','Estate Cabernet bottle','bottle',1,78),('PINOT-BTL','Razorback Pinot bottle','bottle',4,72),('MERLOT-BTL','Merlot Estate bottle','bottle',7,62),('ROSE-BTL','Rosalee Rosé bottle','bottle',2,38),('CLUB-ALLOC','Wine club allocation','club',None,150)]
    insert('products',['sku','product_name','category','wine_id','unit_price'],prods)
    order_specs=[(1,1,None,today,'onsite','open',[(1,2),(2,1),(3,1),(4,2),(5,1),(6,1),(7,2)]),(2,3,3,today-timedelta(days=21),'onsite','paid',[(9,2),(10,1)]),(3,3,None,today-timedelta(days=60),'shipment','paid',[(8,2)]),(4,2,2,today-timedelta(days=30),'onsite','paid',[(10,3),(1,2)]),(5,1,None,today,'pickup','paid',[(12,1)]),(6,6,None,today,'pickup','paid',[(12,1)]),(7,4,None,today,'pickup','paid',[(12,1)]),(8,8,None,today-timedelta(days=5),'pickup','paid',[(12,1)]),(9,10,None,today-timedelta(days=30),'pickup','paid',[(12,1)]),(10,5,None,today-timedelta(days=7),'onsite','paid',[(11,2)])]
    item_id=0
    for oid,gid,vid,od,typ,status,items in order_specs:
        subtotal=0
        for pid,qty in items:
            price=prods[pid-1][4]
            subtotal+=price*qty
            item_id+=1
            cur.execute('INSERT INTO order_items VALUES (?,?,?,?,?,?,?)',(item_id,oid,pid,qty,price,price*qty,None)) if False else None
        tax=round(subtotal*0.0875,2)
        cur.execute('INSERT INTO orders (order_id,guest_id,visit_id,external_order_id,order_datetime,order_type,status,subtotal,tax_amount,total_amount) VALUES (?,?,?,?,?,?,?,?,?,?)',(oid,gid,vid,f'DEMO-POS-{oid}',ts(od,13),typ,status,subtotal,tax,round(subtotal+tax,2)))
        for pid,qty in items:
            price=prods[pid-1][4]
            cur.execute('INSERT INTO order_items (order_id,product_id,quantity,unit_price,line_total,notes) VALUES (?,?,?,?,?,?)',(oid,pid,qty,price,price*qty,None))
        if status=='paid': cur.execute('INSERT INTO payments (order_id,amount,payment_method,payment_status,paid_at) VALUES (?,?,?,?,?)',(oid,round(subtotal+tax,2),'card','completed',ts(od,15)))
    insert('club_orders',['membership_id','order_id','release_date','scheduled_pickup_date','pickup_status','picked_up_at'],[(1,5,day,day,'ready',None),(3,6,day,day,'ready',None),(2,7,day,day,'pending',None),(4,8,(today-timedelta(days=5)).isoformat(),day,'ready',None),(6,9,(today-timedelta(days=30)).isoformat(),(today-timedelta(days=15)).isoformat(),'picked_up',ts(today-timedelta(days=15),14))])
    insert('inventory_locations',['location_name','location_type'],[('Tasting Room','retail'),('Cellar','storage')])
    insert('inventory',['wine_id','location_id','bottles_on_hand','bottles_reserved','updated_at'],[(wid,loc,rng.randint(8,45) if loc==1 else rng.randint(60,200),rng.randint(0,4),now) for wid in range(1,10) for loc in (1,2)])
    insert('complimentary_wine_rules',['wine_id','club_tier','max_glasses','valid_from','valid_until','is_active'],[(2,'Classic',1,(today-timedelta(days=60)).isoformat(),(today+timedelta(days=60)).isoformat(),1),(7,'Reserve',2,(today-timedelta(days=60)).isoformat(),(today+timedelta(days=60)).isoformat(),1),(9,None,1,(today-timedelta(days=60)).isoformat(),(today+timedelta(days=60)).isoformat(),1)])
    insert('wine_pours',['visit_id','wine_id','poured_at','volume_ml','is_complimentary','reason'],[(2,7,ts(today-timedelta(days=30),15),90,1,'Member tasting'),(3,4,ts(today-timedelta(days=21),14),90,0,None)])
    insert('guest_preferences',['guest_id','wine_id','preference_type','intensity','comment','visit_id','recorded_at'],[(2,6,'dislike',1,'Did not enjoy Chardonnay Langley Hill.',2,ts(today-timedelta(days=30),16)),(2,7,'like',5,'Loved the first Merlot.',2,ts(today-timedelta(days=30),16)),(2,8,'like',5,'Loved the second Merlot.',2,ts(today-timedelta(days=30),16)),(3,4,'like',5,'Enjoyed Razorback Pinot Noir.',3,ts(today-timedelta(days=21),15)),(3,1,'like',4,'Likes structured reds.',3,ts(today-timedelta(days=21),15)),(10,2,'like',4,'Enjoyed Rosé.',1,ts(today-timedelta(days=14),14))])
    insert('guest_notes',['guest_id','visit_id','note_type','note_text','created_at'],[(2,2,'follow_up','Prefers Merlot; avoid recommending Langley Hill Chardonnay.',ts(today-timedelta(days=30),16)),(3,3,'service','Interested in wine club benefits and Pinot Noir.',ts(today-timedelta(days=21),15)),(1,None,'celebration','Anniversary visit scheduled.',now)])
    insert('events',['organizer_guest_id','event_type','event_start','event_end','expected_guests','status','special_requests'],[(4,'Corporate reception',ts(today+timedelta(days=35),17),ts(today+timedelta(days=35),20),25,'confirmed','Outdoor space preferred.'),(8,'Engagement party',ts(today+timedelta(days=60),16),ts(today+timedelta(days=60),20),35,'inquiry','Vegetarian options.')])
    insert('staff',['first_name','last_name','role','is_active'],[('Ari','Host','host',1),('Blake','Server','server',1),('Charlie','Server','server',1),('Devin','Manager','manager',1),('Emery','Sommelier','sommelier',1)])
    insert('staff_shifts',['staff_id','shift_start','shift_end','role_assigned'],[(i,ts(today,10),ts(today,18),role) for i,role in enumerate(['host','server','server','manager','sommelier'],1)])
    insert('daily_operations',['operation_date','total_reservations','total_guests','walk_in_guests','staff_hours','total_revenue','weather_condition'],[((today-timedelta(days=n)).isoformat(),rng.randint(6,22),rng.randint(15,75),rng.randint(0,18),rng.randint(24,56),round(rng.uniform(800,5500),2),rng.choice(['sunny','cloudy','rain'])) for n in range(1,91)])
    insert('weather_forecasts',['forecast_date','issued_at','high_temp_c','precipitation_probability','weather_condition'],[((today+timedelta(days=n)).isoformat(),now,rng.randint(12,26),round(rng.random(),2),rng.choice(['sunny','cloudy','rain'])) for n in range(8)])
    insert('holiday_calendar',['holiday_date','holiday_name','holiday_type'],[((today+timedelta(days=5)).isoformat(),'Demo seasonal holiday','local')])
    insert('staffing_rules',['role','guests_per_staff','minimum_staff','effective_from','effective_until'],[('host',60,1,(today-timedelta(days=365)).isoformat(),None),('server',18,2,(today-timedelta(days=365)).isoformat(),None),('manager',100,1,(today-timedelta(days=365)).isoformat(),None)])
    insert('vineyard_blocks',['block_name','elevation_m','slope_aspect','soil_type','microclimate_notes','viticulture_notes'],[('Razorback',550,'Southwest','Demo loam','Illustrative; not verified.','Illustrative block data.'),('Rapley Trail',430,'East','Demo shale','Illustrative; not verified.','Illustrative block data.'),('Estate',320,'South','Demo clay','Illustrative; not verified.','Illustrative block data.')])
    insert('wine_vineyard_sources',['wine_id','block_id','fruit_percentage'],[(4,1,100),(5,2,100),(1,3,100),(7,3,100),(8,3,100)])
    insert('wine_production',['wine_id','harvest_date','harvest_brix','fermentation_method','maceration_hours','malolactic_status','fermentation_notes'],[(i,f'{wines[i-1][1]}-09-20',round(rng.uniform(21,25),1), 'DEMO ONLY: hypothetical fermentation',48 if i==2 else 240,'complete' if i in (1,4,5,7,8) else 'none','Synthetic teaching data; do not present as actual Fogarty winemaking facts.') for i in range(1,10)])
    insert('wine_aging',['wine_id','aging_months','vessel_type','new_oak_pct','used_oak_pct','aging_notes'],[(1,20,'Oak barrels',35,65,'Illustrative only; not a winery technical specification.'),(4,12,'Oak barrels',25,75,'Illustrative only.'),(5,12,'Oak barrels',20,80,'Illustrative only.'),(7,16,'Oak barrels',30,70,'Illustrative only.')])
    insert('wine_technical_notes',['wine_id','topic','question','explanation','source_document','verified_at'],[(1,'aging','How long is Cabernet aged?','DEMO ONLY: use verified winery tech sheet for actual aging and oak percentages.','Synthetic sample; not verified',None),(2,'maceration','How is Rosalee made?','DEMO ONLY: actual Rosalee maceration time requires a verified tech sheet.','Synthetic sample; not verified',None),(3,'orange wine','How is Samsun made?','DEMO ONLY: orange wine generally involves skin contact; actual method not verified.','Synthetic sample; not verified',None),(4,'sensory','Why might Razorback taste gamey?','Possible explanations include fermentation and aging effects; specific causes require winery verification.','General education only',None),(5,'alcohol','Why does altitude not predict alcohol alone?','Ripeness, exposure, harvest timing and fermentation all matter; site-specific claims require data.','General education only',None)])
    insert('wine_knowledge_base',['topic','question','short_answer','technical_answer','source_reference','last_reviewed'],[('malolactic fermentation','What is malolactic fermentation?','A bacterial conversion of sharper malic acid into softer lactic acid.','Typically carried out by lactic acid bacteria; may reduce perceived acidity and produce buttery notes in some wines.','General wine education',day),('rosé styles','How does Tavel differ from Provence rosé?','Tavel is often fuller-bodied, while many Provence rosés are lighter and paler.','Styles vary by producer, blend and maceration choices.','General wine education',day)])
    insert('external_system_links',['entity_type','internal_entity_id','source_system','external_entity_id','last_synced_at'],[('reservation',rid,src,f'DEMO-{src}-{rid}',now) for rid,_,src,*_ in reservations]+[('order',i,'DemoPOS',f'DEMO-POS-{i}',now) for i in range(1,11)])
    insert('integration_events',['source_system','entity_type','entity_id','operation','status','request_payload','response_payload','created_at'],[('Resy','reservation',1,'import','success','{"demo":true}','{"demo":true}',now),('Tock','reservation',3,'import','success','{"demo":true}','{"demo":true}',now)])
    conn.commit()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--db',type=Path,default=Path(__file__).with_name('winery_demo.sqlite'))
    ap.add_argument('--reset',action='store_true',help='Delete the existing database and recreate it')
    args=ap.parse_args()
    if args.reset and args.db.exists(): args.db.unlink()
    args.db.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(args.db) as conn:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.executescript(SCHEMA)
        count=conn.execute('SELECT COUNT(*) FROM guests').fetchone()[0]
        if count==0: seed(conn,datetime.now(TZ).date())
        elif not args.reset: print('Existing data preserved; use --reset to regenerate sample data.')
        problems=conn.execute('PRAGMA foreign_key_check').fetchall()
        if problems: raise RuntimeError(f'Foreign key errors: {problems}')
        counts=conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        print(f'Database: {args.db.resolve()}')
        print(f'Tables: {len(counts)}')
        for (name,) in counts: print(f'  {name:28} {conn.execute("SELECT COUNT(*) FROM " + name).fetchone()[0]:>4} rows')
        print('Sample data is fictional; no external service was accessed.')

if __name__=='__main__': main()
