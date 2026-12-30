# Folders

list_folders shows the personal folders and the folders of every team the
account belongs to, each with a path such as "Newsroom / Elections".

Use a path as the `folder` argument of create_chart, duplicate_chart,
move_chart, or as `parent` in create_folder.

Call list_folders before create_folder, to check that a suitable folder does not
already exist. A folder made inside a team's folder belongs to that team, and
moving a chart into a team's folder moves it into the team.
