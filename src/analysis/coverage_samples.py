"""Frame-sample ranges, not continuous presence estimates."""
def sample_ranges(frames):
    values=tuple(frames)
    if any(type(n) is not int or n<0 for n in values):raise ValueError("Invalid frame")
    groups=[]
    for n in sorted(set(values)):
        if groups and n==groups[-1][1]+1:groups[-1]=(groups[-1][0],n)
        else:groups.append((n,n))
    return tuple(groups)
