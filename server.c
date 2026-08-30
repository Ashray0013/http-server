#include <stdio.h>
#include <unistd.h>

int main() {
    // setbuf(stdout, NULL); // disable buffering
    while (1) {
        printf("waiting for request...\n");
        sleep(1);
    }
    return 0;
}
