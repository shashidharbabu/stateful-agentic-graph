const express = require("express");
const path = require("path");

const app = express();

app.set("view engine", "ejs");
app.set("views", path.join(__dirname, "views"));
app.use(express.static(path.join(__dirname, "public")));
app.use(express.urlencoded({ extended: true })); // parse form data

let books = [
  { id: 1, title: "The Hobbit", author: "J.R.R. Tolkien" },
  { id: 2, title: "1984", author: "George Orwell" }
];

const nextId = () => (books.length ? Math.max(...books.map(b => b.id)) + 1 : 1);

const highestId = () => (books.length ? Math.max(...books.map(b => b.id)) : null);

app.get("/", (req, res) => {
  res.render("index", { books });
});
app.post("/books", (req, res) => {
  const { title, author } = req.body;
  if (!title || !author) {
    return res.redirect("/");
  }
  books.push({ id: nextId(), title: title.trim(), author: author.trim() });
  res.redirect("/");
});

app.post("/books/1/update", (req, res) => {
  const idx = books.findIndex(b => b.id === 1);
  const updated = { id: 1, title: "Harry Potter", author: "J.K Rowling" };

  if (idx > -1) {
    books[idx] = updated;
  } else {
    books.push(updated);
  }
  res.redirect("/");
});

app.post("/books/delete-highest", (req, res) => {
  const maxId = highestId();
  if (maxId !== null) {
    books = books.filter(b => b.id !== maxId);
  }
  res.redirect("/");
});

/// start server
const PORT = process.env.PORT || 3000;
app.listen(PORT, () => {
  console.log(`Books app running at http://localhost:${PORT}`);
});
