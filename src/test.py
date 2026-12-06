import math

# [0, 1, 2,]

max_len = -1
num = 0

def get_sequence(x):

    if x == 1:
        # print(1)
        return 
    
    if x % 2 == 0:
        x = x / 2
        
    
    else:
        x = 3 * x + 1
        
    print(x)
    get_sequence(x)
    
        

    

x = 40
get_sequence(x)




