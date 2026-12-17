CREATE TABLE students(owner TEXT, id TEXT, name TEXT NOT NULL, v INTEGER DEFAULT 0, data TEXT DEFAULT '{}', secret TEXT, salt TEXT, failures INTEGER DEFAULT 0, until_ms INTEGER DEFAULT 0, email TEXT, phone TEXT, pending TEXT, PRIMARY KEY (owner,id));
--> statement-breakpoint
CREATE TABLE devices(owner TEXT, student TEXT, token TEXT, until_ms INTEGER NOT NULL, PRIMARY KEY(owner,student,token));
--> statement-breakpoint
CREATE TABLE events(owner TEXT, student TEXT, op TEXT, kind TEXT NOT NULL, task TEXT NOT NULL, recorded INTEGER NOT NULL, attempt INTEGER NOT NULL, points INTEGER, PRIMARY KEY(owner,student,op));
