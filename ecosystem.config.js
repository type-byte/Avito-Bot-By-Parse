module.exports = {
  apps : [{
    name   : "avito-bot",
    script : "xvfb-run",
    args   : "-a python avito_bot.py",
    interpreter: "none"
  }]
}