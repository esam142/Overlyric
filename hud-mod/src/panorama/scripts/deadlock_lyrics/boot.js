// Loaded once by Deadlock's latest_news layout, which lives for the whole game process.
// It puts the lyrics layer on the top UI panel so it shows in every match.
(function () {
  let root = $.GetContextPanel()
  while (root.GetParent()) root = root.GetParent()
  if (root.FindChildTraverse('DeadlockLyricsHost')) return
  const host = $.CreatePanel('Panel', root, 'DeadlockLyricsHost')
  host.hittest = false
  host.style.width = '100%'
  host.style.height = '100%'
  host.style.zIndex = 9999
  host.BLoadLayout('file://{resources}/layout/deadlock_lyrics/lyrics.xml', false, false)
})()
