// Executed automatically by mongo:7 docker-entrypoint-initdb.d on NEW volumes.
// Creates a dedicated least-privilege application user scoped ONLY to MONGO_DB.
const appDbName = process.env.MONGO_DB || "athletix";
const appUser = process.env.MONGO_APP_USER;
const appPassword = process.env.MONGO_APP_PASSWORD;

if (!appUser || !appPassword) {
  throw new Error("MONGO_APP_USER and MONGO_APP_PASSWORD must be set for database initialization.");
}

const appDb = db.getSiblingDB(appDbName);
const existing = appDb.getUser(appUser);

if (!existing) {
  appDb.createUser({
    user: appUser,
    pwd: appPassword,
    roles: [{ role: "readWrite", db: appDbName }],
  });
  print(`Created least-privilege MongoDB user '${appUser}' with readWrite on '${appDbName}'.`);
} else {
  print(`MongoDB user '${appUser}' already exists on '${appDbName}'; skipping creation.`);
}
