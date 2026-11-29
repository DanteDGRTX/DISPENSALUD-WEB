import jenkins.model.Jenkins

// Keep the setup wizard and its administrator creation; builds use a later agent.
def instance = Jenkins.get()
instance.setNumExecutors(0)
instance.save()
