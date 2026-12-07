// Command fixture-bundle encodes the committed synthetic evidence for packaging.
// Run it from the repository root. It writes the format-1 bundle to stdout.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"

	"github.com/raimbekalish/faultline/internal/bundle"
)

func main() {
	if err := writeFixture(); err != nil {
		fmt.Fprintln(os.Stderr, "encode synthetic evidence:", err)
		os.Exit(1)
	}
}

func writeFixture() error {
	raw, err := os.ReadFile("internal/contracts/testdata/v1/complete.json")
	if err != nil {
		return err
	}
	var evidence bundle.Evidence
	if err := json.Unmarshal(raw, &evidence); err != nil {
		return err
	}
	data, err := bundle.Build(context.Background(), evidence)
	if err != nil {
		return err
	}
	_, err = os.Stdout.Write(data)
	return err
}
