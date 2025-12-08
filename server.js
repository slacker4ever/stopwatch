
import express from "express";
import cors from "cors";
import { db } from "./db.js";

const app = express();
app.use(cors());
app.use(express.json());

app.get("/init", async (req, res) => {
  await db.query(`
    CREATE TABLE IF NOT EXISTS users (
      id SERIAL PRIMARY KEY,
      username TEXT UNIQUE,
      coins INT DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS sessions (
      id SERIAL PRIMARY KEY,
      user_id INT REFERENCES users(id),
      start_iso TEXT,
      secs INT
    );
  `);

  res.send("OK");
});

app.post("/login", async (req, res) => {
  const { username } = req.body;

  let u = await db.query("SELECT * FROM users WHERE username=$1", [username]);

  if (u.rows.length === 0) {
    u = await db.query(
      "INSERT INTO users (username, coins) VALUES ($1, 0) RETURNING *",
      [username]
    );
  }

  res.json(u.rows[0]);
});

app.get("/data/:user", async (req, res) => {
  const username = req.params.user;

  const user = await db.query("SELECT * FROM users WHERE username=$1", [
    username
  ]);

  if (user.rows.length === 0) return res.json({ error: "User not found" });

  const sessions = await db.query(
    "SELECT * FROM sessions WHERE user_id=$1",
    [user.rows[0].id]
  );

  res.json({
    coins: user.rows[0].coins,
    sessions: sessions.rows
  });
});

app.post("/session", async (req, res) => {
  const { username, startISO, secs } = req.body;

  const user = await db.query("SELECT * FROM users WHERE username=$1", [
    username
  ]);

  await db.query(
    "INSERT INTO sessions (user_id, start_iso, secs) VALUES ($1,$2,$3)",
    [user.rows[0].id, startISO, secs]
  );

  res.json({ success: true });
});

app.post("/coins", async (req, res) => {
  const { username, coins } = req.body;

  await db.query("UPDATE users SET coins=$1 WHERE username=$2", [
    coins,
    username
  ]);

  res.json({ success: true });
});

app.listen(process.env.PORT || 3000, () => console.log("API running"));
