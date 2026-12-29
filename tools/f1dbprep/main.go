// Command f1dbprep converts an authentic F1DB release JSON file into Nift
// per-page contexts, content shells and tracking metadata.
//
// It is the compiled preparation stage for the Operation 1.80 catalogue.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	stdjson "encoding/json"
	"flag"
	"fmt"
	json "github.com/bytedance/sonic"
	"os"
	"path/filepath"
	"runtime"
	"runtime/debug"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
	"unsafe"
)

var fastJSON = json.Config{SortMapKeys: true, NoValidateJSONMarshaler: true, NoValidateJSONSkip: true}.Froze()

var fastUnsorted = json.ConfigFastest

var marshalAPI = fastJSON

type Driver struct {
	ID                       string  `json:"id"`
	Name                     string  `json:"name"`
	FirstName                string  `json:"firstName"`
	LastName                 string  `json:"lastName"`
	FullName                 string  `json:"fullName"`
	Abbreviation             string  `json:"abbreviation"`
	Gender                   string  `json:"gender"`
	DateOfBirth              *string `json:"dateOfBirth"`
	DateOfDeath              *string `json:"dateOfDeath"`
	PlaceOfBirth             *string `json:"placeOfBirth"`
	CountryID                *string `json:"countryId"`
	NationalityCountryID     *string `json:"nationalityCountryId"`
	FamilyRelationships      any     `json:"familyRelationships"`
	BestChampionshipPosition *int    `json:"bestChampionshipPosition"`
	BestStartingGridPosition *int    `json:"bestStartingGridPosition"`
	BestRaceResult           *int    `json:"bestRaceResult"`
	BestSprintRaceResult     *int    `json:"bestSprintRaceResult"`
	TotalChampionshipWins    int     `json:"totalChampionshipWins"`
	TotalRaceEntries         int     `json:"totalRaceEntries"`
	TotalRaceStarts          int     `json:"totalRaceStarts"`
	TotalRaceWins            int     `json:"totalRaceWins"`
	TotalRaceLaps            int     `json:"totalRaceLaps"`
	TotalPodiums             int     `json:"totalPodiums"`
	TotalPoints              float64 `json:"totalPoints"`
	TotalChampionshipPoints  float64 `json:"totalChampionshipPoints"`
	TotalPolePositions       int     `json:"totalPolePositions"`
	TotalFastestLaps         int     `json:"totalFastestLaps"`
	TotalSprintRaceStarts    int     `json:"totalSprintRaceStarts"`
	TotalSprintRaceWins      int     `json:"totalSprintRaceWins"`
	TotalDriverOfTheDay      int     `json:"totalDriverOfTheDay"`
	TotalGrandSlams          int     `json:"totalGrandSlams"`
}

type Constructor struct {
	ID                       string  `json:"id"`
	Name                     string  `json:"name"`
	FullName                 string  `json:"fullName"`
	CountryID                *string `json:"countryId"`
	BestChampionshipPosition *int    `json:"bestChampionshipPosition"`
	BestStartingGridPosition *int    `json:"bestStartingGridPosition"`
	BestRaceResult           *int    `json:"bestRaceResult"`
	BestSprintRaceResult     *int    `json:"bestSprintRaceResult"`
	TotalChampionshipWins    int     `json:"totalChampionshipWins"`
	TotalRaceEntries         int     `json:"totalRaceEntries"`
	TotalRaceStarts          int     `json:"totalRaceStarts"`
	TotalRaceWins            int     `json:"totalRaceWins"`
	Total1And2Finishes       int     `json:"total1And2Finishes"`
	TotalRaceLaps            int     `json:"totalRaceLaps"`
	TotalPodiums             int     `json:"totalPodiums"`
	TotalPodiumRaces         int     `json:"totalPodiumRaces"`
	TotalPoints              float64 `json:"totalPoints"`
	TotalChampionshipPoints  float64 `json:"totalChampionshipPoints"`
	TotalPolePositions       int     `json:"totalPolePositions"`
	TotalFastestLaps         int     `json:"totalFastestLaps"`
	TotalSprintRaceStarts    int     `json:"totalSprintRaceStarts"`
	TotalSprintRaceWins      int     `json:"totalSprintRaceWins"`
}

type CircuitLayout struct {
	ID        string  `json:"id"`
	Effective bool    `json:"effective"`
	Length    float64 `json:"length"`
	Turns     int     `json:"turns"`
}

type Circuit struct {
	ID             string          `json:"id"`
	Name           string          `json:"name"`
	FullName       string          `json:"fullName"`
	PreviousNames  any             `json:"previousNames"`
	Type           string          `json:"type"`
	Direction      string          `json:"direction"`
	PlaceName      *string         `json:"placeName"`
	CountryID      *string         `json:"countryId"`
	Latitude       *float64        `json:"latitude"`
	Longitude      *float64        `json:"longitude"`
	Length         *float64        `json:"length"`
	Turns          *int            `json:"turns"`
	Layouts        []CircuitLayout `json:"layouts"`
	TotalRacesHeld int             `json:"totalRacesHeld"`
}

type GrandPrix struct {
	ID             string  `json:"id"`
	Name           string  `json:"name"`
	FullName       string  `json:"fullName"`
	ShortName      *string `json:"shortName"`
	Abbreviation   *string `json:"abbreviation"`
	CountryID      *string `json:"countryId"`
	TotalRacesHeld int     `json:"totalRacesHeld"`
}

type Engine struct {
	ID                 string   `json:"id"`
	EngineManufacturer string   `json:"engineManufacturerId"`
	Name               string   `json:"name"`
	FullName           string   `json:"fullName"`
	Capacity           *float64 `json:"capacity"`
	Configuration      *string  `json:"configuration"`
	Aspiration         *string  `json:"aspiration"`
}

type EngineManufacturer struct {
	ID                       string  `json:"id"`
	Name                     string  `json:"name"`
	FullName                 string  `json:"fullName"`
	CountryID                *string `json:"countryId"`
	BestChampionshipPosition *int    `json:"bestChampionshipPosition"`
	BestStartingGridPosition *int    `json:"bestStartingGridPosition"`
	BestRaceResult           *int    `json:"bestRaceResult"`
	BestSprintRaceResult     *int    `json:"bestSprintRaceResult"`
	TotalChampionshipWins    int     `json:"totalChampionshipWins"`
	TotalRaceEntries         int     `json:"totalRaceEntries"`
	TotalRaceStarts          int     `json:"totalRaceStarts"`
	TotalRaceWins            int     `json:"totalRaceWins"`
	Total1And2Finishes       int     `json:"total1And2Finishes"`
	TotalRaceLaps            int     `json:"totalRaceLaps"`
	TotalPodiums             int     `json:"totalPodiums"`
	TotalPodiumRaces         int     `json:"totalPodiumRaces"`
	TotalPoints              float64 `json:"totalPoints"`
	TotalChampionshipPoints  float64 `json:"totalChampionshipPoints"`
	TotalPolePositions       int     `json:"totalPolePositions"`
	TotalFastestLaps         int     `json:"totalFastestLaps"`
	TotalSprintRaceStarts    int     `json:"totalSprintRaceStarts"`
	TotalSprintRaceWins      int     `json:"totalSprintRaceWins"`
}

type TyreManufacturer struct {
	ID                       string  `json:"id"`
	Name                     string  `json:"name"`
	CountryID                *string `json:"countryId"`
	BestChampionshipPosition *int    `json:"bestChampionshipPosition"`
	BestStartingGridPosition *int    `json:"bestStartingGridPosition"`
	BestRaceResult           *int    `json:"bestRaceResult"`
	BestSprintRaceResult     *int    `json:"bestSprintRaceResult"`
	TotalChampionshipWins    int     `json:"totalChampionshipWins"`
	TotalRaceEntries         int     `json:"totalRaceEntries"`
	TotalRaceStarts          int     `json:"totalRaceStarts"`
	TotalRaceWins            int     `json:"totalRaceWins"`
	TotalRaceLaps            int     `json:"totalRaceLaps"`
	TotalPodiums             int     `json:"totalPodiums"`
	TotalPodiumRaces         int     `json:"totalPodiumRaces"`
	TotalPoints              float64 `json:"totalPoints"`
	TotalPolePositions       int     `json:"totalPolePositions"`
	TotalFastestLaps         int     `json:"totalFastestLaps"`
	TotalSprintRaceStarts    int     `json:"totalSprintRaceStarts"`
	TotalSprintRaceWins      int     `json:"totalSprintRaceWins"`
}

type Country struct {
	ID   string `json:"id"`
	Name string `json:"name"`
}

type Chassis struct {
	ID            string `json:"id"`
	ConstructorID string `json:"constructorId"`
	Name          string `json:"name"`
	FullName      string `json:"fullName"`
}

type Entrant struct {
	ID   string `json:"id"`
	Name string `json:"name"`
}

type SeasonDriver struct {
	Year                     int     `json:"year"`
	DriverID                 string  `json:"driverId"`
	PositionNumber           *int    `json:"positionNumber"`
	PositionText             *string `json:"positionText"`
	BestStartingGridPosition *int    `json:"bestStartingGridPosition"`
	BestRaceResult           *int    `json:"bestRaceResult"`
	BestSprintRaceResult     *int    `json:"bestSprintRaceResult"`
	TotalRaceEntries         int     `json:"totalRaceEntries"`
	TotalRaceStarts          int     `json:"totalRaceStarts"`
	TotalRaceWins            int     `json:"totalRaceWins"`
	TotalRaceLaps            int     `json:"totalRaceLaps"`
	TotalPodiums             int     `json:"totalPodiums"`
	TotalPoints              float64 `json:"totalPoints"`
	TotalPolePositions       int     `json:"totalPolePositions"`
	TotalFastestLaps         int     `json:"totalFastestLaps"`
	TotalSprintRaceStarts    int     `json:"totalSprintRaceStarts"`
	TotalSprintRaceWins      int     `json:"totalSprintRaceWins"`
	TotalDriverOfTheDay      int     `json:"totalDriverOfTheDay"`
	TotalGrandSlams          int     `json:"totalGrandSlams"`
}

type SeasonConstructor struct {
	Year                     int     `json:"year"`
	ConstructorID            string  `json:"constructorId"`
	PositionNumber           *int    `json:"positionNumber"`
	PositionText             *string `json:"positionText"`
	BestStartingGridPosition *int    `json:"bestStartingGridPosition"`
	BestRaceResult           *int    `json:"bestRaceResult"`
	BestSprintRaceResult     *int    `json:"bestSprintRaceResult"`
	TotalRaceEntries         int     `json:"totalRaceEntries"`
	TotalRaceStarts          int     `json:"totalRaceStarts"`
	TotalRaceWins            int     `json:"totalRaceWins"`
	Total1And2Finishes       int     `json:"total1And2Finishes"`
	TotalRaceLaps            int     `json:"totalRaceLaps"`
	TotalPodiums             int     `json:"totalPodiums"`
	TotalPodiumRaces         int     `json:"totalPodiumRaces"`
	TotalPoints              float64 `json:"totalPoints"`
	TotalPolePositions       int     `json:"totalPolePositions"`
	TotalFastestLaps         int     `json:"totalFastestLaps"`
	TotalSprintRaceStarts    int     `json:"totalSprintRaceStarts"`
	TotalSprintRaceWins      int     `json:"totalSprintRaceWins"`
}

type SeasonEM struct {
	Year                 int     `json:"year"`
	EngineManufacturerID string  `json:"engineManufacturerId"`
	PositionNumber       *int    `json:"positionNumber"`
	PositionText         *string `json:"positionText"`
	TotalRaceStarts      int     `json:"totalRaceStarts"`
	TotalRaceWins        int     `json:"totalRaceWins"`
	TotalPodiums         int     `json:"totalPodiums"`
	TotalPoints          float64 `json:"totalPoints"`
}

type SeasonTM struct {
	Year               int     `json:"year"`
	TyreManufacturerID string  `json:"tyreManufacturerId"`
	TotalRaceStarts    int     `json:"totalRaceStarts"`
	TotalRaceWins      int     `json:"totalRaceWins"`
	TotalPodiums       int     `json:"totalPodiums"`
	TotalPoints        float64 `json:"totalPoints"`
}

type DriverStanding struct {
	PositionDisplayOrder int     `json:"positionDisplayOrder"`
	PositionNumber       *int    `json:"positionNumber"`
	PositionText         *string `json:"positionText"`
	DriverID             string  `json:"driverId"`
	Points               float64 `json:"points"`
	PositionsGained      *int    `json:"positionsGained"`
	ChampionshipWon      *bool   `json:"championshipWon"`
}

type ConstructorStanding struct {
	PositionDisplayOrder int     `json:"positionDisplayOrder"`
	PositionNumber       *int    `json:"positionNumber"`
	PositionText         *string `json:"positionText"`
	ConstructorID        string  `json:"constructorId"`
	EngineManufacturerID *string `json:"engineManufacturerId"`
	Points               float64 `json:"points"`
	PositionsGained      *int    `json:"positionsGained"`
	ChampionshipWon      *bool   `json:"championshipWon"`
}

type SeasonEntrantConstructor struct {
	ConstructorID        string  `json:"constructorId"`
	EngineManufacturerID *string `json:"engineManufacturerId"`
	Chassis              []struct {
		ChassisID string `json:"chassisId"`
	} `json:"chassis"`
	Engines []struct {
		EngineID string `json:"engineId"`
	} `json:"engines"`
	Drivers []struct {
		DriverID   string  `json:"driverId"`
		Rounds     []int   `json:"rounds"`
		RoundsText *string `json:"roundsText"`
		TestDriver *bool   `json:"testDriver"`
	} `json:"drivers"`
}

type SeasonEntrant struct {
	EntrantID    *string                    `json:"entrantId"`
	CountryID    *string                    `json:"countryId"`
	Constructors []SeasonEntrantConstructor `json:"constructors"`
}

type Season struct {
	Year                 int                   `json:"year"`
	Entrants             []SeasonEntrant       `json:"entrants"`
	Constructors         []SeasonConstructor   `json:"constructors"`
	EngineManufacturers  []SeasonEM            `json:"engineManufacturers"`
	TyreManufacturers    []SeasonTM            `json:"tyreManufacturers"`
	Drivers              []SeasonDriver        `json:"drivers"`
	DriverStandings      []DriverStanding      `json:"driverStandings"`
	ConstructorStandings []ConstructorStanding `json:"constructorStandings"`
}

type RaceResult struct {
	PositionDisplayOrder        int      `json:"positionDisplayOrder"`
	PositionNumber              *int     `json:"positionNumber"`
	PositionText                *string  `json:"positionText"`
	DriverNumber                *string  `json:"driverNumber"`
	DriverID                    string   `json:"driverId"`
	ConstructorID               string   `json:"constructorId"`
	EngineManufacturerID        *string  `json:"engineManufacturerId"`
	TyreManufacturerID          *string  `json:"tyreManufacturerId"`
	SharedCar                   *bool    `json:"sharedCar"`
	Laps                        *int     `json:"laps"`
	Time                        *string  `json:"time"`
	TimeMillis                  *int     `json:"timeMillis"`
	TimePenalty                 *string  `json:"timePenalty"`
	TimePenaltyMillis           *int     `json:"timePenaltyMillis"`
	Gap                         *string  `json:"gap"`
	GapMillis                   *int     `json:"gapMillis"`
	GapLaps                     *int     `json:"gapLaps"`
	Interval                    *string  `json:"interval"`
	IntervalMillis              *int     `json:"intervalMillis"`
	ReasonRetired               *string  `json:"reasonRetired"`
	Points                      *float64 `json:"points"`
	PolePosition                *bool    `json:"polePosition"`
	QualificationPositionNumber *int     `json:"qualificationPositionNumber"`
	QualificationPositionText   *string  `json:"qualificationPositionText"`
	GridPositionNumber          *int     `json:"gridPositionNumber"`
	GridPositionText            *string  `json:"gridPositionText"`
	PositionsGained             *int     `json:"positionsGained"`
	PitStops                    *int     `json:"pitStops"`
	FastestLap                  *bool    `json:"fastestLap"`
	DriverOfTheDay              *bool    `json:"driverOfTheDay"`
	GrandSlam                   *bool    `json:"grandSlam"`
}

type QualifyingResult struct {
	PositionDisplayOrder int     `json:"positionDisplayOrder"`
	PositionNumber       *int    `json:"positionNumber"`
	PositionText         *string `json:"positionText"`
	DriverNumber         *string `json:"driverNumber"`
	DriverID             string  `json:"driverId"`
	ConstructorID        string  `json:"constructorId"`
	EngineManufacturerID *string `json:"engineManufacturerId"`
	TyreManufacturerID   *string `json:"tyreManufacturerId"`
	Time                 *string `json:"time"`
	TimeMillis           *int    `json:"timeMillis"`
	Q1                   *string `json:"q1"`
	Q1Millis             *int    `json:"q1Millis"`
	Q2                   *string `json:"q2"`
	Q2Millis             *int    `json:"q2Millis"`
	Q3                   *string `json:"q3"`
	Q3Millis             *int    `json:"q3Millis"`
	Gap                  *string `json:"gap"`
	GapMillis            *int    `json:"gapMillis"`
	Interval             *string `json:"interval"`
	IntervalMillis       *int    `json:"intervalMillis"`
	Laps                 *int    `json:"laps"`
}

type SprintResult struct {
	PositionDisplayOrder        int      `json:"positionDisplayOrder"`
	PositionNumber              *int     `json:"positionNumber"`
	PositionText                *string  `json:"positionText"`
	DriverNumber                *string  `json:"driverNumber"`
	DriverID                    string   `json:"driverId"`
	ConstructorID               string   `json:"constructorId"`
	EngineManufacturerID        *string  `json:"engineManufacturerId"`
	TyreManufacturerID          *string  `json:"tyreManufacturerId"`
	SharedCar                   *bool    `json:"sharedCar"`
	Laps                        *int     `json:"laps"`
	Time                        *string  `json:"time"`
	TimeMillis                  *int     `json:"timeMillis"`
	TimePenalty                 *string  `json:"timePenalty"`
	TimePenaltyMillis           *int     `json:"timePenaltyMillis"`
	Gap                         *string  `json:"gap"`
	GapMillis                   *int     `json:"gapMillis"`
	GapLaps                     *int     `json:"gapLaps"`
	Interval                    *string  `json:"interval"`
	IntervalMillis              *int     `json:"intervalMillis"`
	ReasonRetired               *string  `json:"reasonRetired"`
	Points                      *float64 `json:"points"`
	PolePosition                *bool    `json:"polePosition"`
	QualificationPositionNumber *int     `json:"qualificationPositionNumber"`
	QualificationPositionText   *string  `json:"qualificationPositionText"`
	GridPositionNumber          *int     `json:"gridPositionNumber"`
	GridPositionText            *string  `json:"gridPositionText"`
	PositionsGained             *int     `json:"positionsGained"`
	PitStops                    *int     `json:"pitStops"`
	FastestLap                  *bool    `json:"fastestLap"`
	DriverOfTheDay              *bool    `json:"driverOfTheDay"`
	GrandSlam                   *bool    `json:"grandSlam"`
}

type GridPosition struct {
	PositionDisplayOrder        int     `json:"positionDisplayOrder"`
	PositionNumber              *int    `json:"positionNumber"`
	PositionText                *string `json:"positionText"`
	DriverNumber                *string `json:"driverNumber"`
	DriverID                    string  `json:"driverId"`
	ConstructorID               string  `json:"constructorId"`
	EngineManufacturerID        *string `json:"engineManufacturerId"`
	TyreManufacturerID          *string `json:"tyreManufacturerId"`
	QualificationPositionNumber *int    `json:"qualificationPositionNumber"`
	QualificationPositionText   *string `json:"qualificationPositionText"`
	GridPenalty                 any     `json:"gridPenalty"`
	GridPenaltyPositions        any     `json:"gridPenaltyPositions"`
	Time                        *string `json:"time"`
	TimeMillis                  *int    `json:"timeMillis"`
}

type FastestLap struct {
	PositionDisplayOrder int     `json:"positionDisplayOrder"`
	PositionNumber       *int    `json:"positionNumber"`
	PositionText         *string `json:"positionText"`
	DriverNumber         *string `json:"driverNumber"`
	DriverID             string  `json:"driverId"`
	ConstructorID        string  `json:"constructorId"`
	EngineManufacturerID *string `json:"engineManufacturerId"`
	TyreManufacturerID   *string `json:"tyreManufacturerId"`
	Lap                  *int    `json:"lap"`
	Time                 *string `json:"time"`
	TimeMillis           *int    `json:"timeMillis"`
	Gap                  *string `json:"gap"`
	GapMillis            *int    `json:"gapMillis"`
	Interval             *string `json:"interval"`
	IntervalMillis       *int    `json:"intervalMillis"`
}

type PitStop struct {
	PositionDisplayOrder int     `json:"positionDisplayOrder"`
	PositionNumber       *int    `json:"positionNumber"`
	PositionText         *string `json:"positionText"`
	DriverNumber         *string `json:"driverNumber"`
	DriverID             string  `json:"driverId"`
	ConstructorID        string  `json:"constructorId"`
	EngineManufacturerID *string `json:"engineManufacturerId"`
	TyreManufacturerID   *string `json:"tyreManufacturerId"`
	Stop                 *int    `json:"stop"`
	Lap                  *int    `json:"lap"`
	Time                 *string `json:"time"`
	TimeMillis           *int    `json:"timeMillis"`
}

type DriverOfTheDay struct {
	PositionDisplayOrder int      `json:"positionDisplayOrder"`
	PositionNumber       *int     `json:"positionNumber"`
	PositionText         *string  `json:"positionText"`
	DriverNumber         *string  `json:"driverNumber"`
	DriverID             string   `json:"driverId"`
	ConstructorID        string   `json:"constructorId"`
	EngineManufacturerID *string  `json:"engineManufacturerId"`
	TyreManufacturerID   *string  `json:"tyreManufacturerId"`
	Percentage           *float64 `json:"percentage"`
}

type Race struct {
	ID                          int                   `json:"id"`
	Year                        int                   `json:"year"`
	Round                       int                   `json:"round"`
	Date                        string                `json:"date"`
	Time                        *string               `json:"time"`
	GrandPrixID                 string                `json:"grandPrixId"`
	OfficialName                *string               `json:"officialName"`
	QualifyingFormat            *string               `json:"qualifyingFormat"`
	SprintQualifyingFormat      *string               `json:"sprintQualifyingFormat"`
	CircuitID                   string                `json:"circuitId"`
	CircuitLayoutID             *string               `json:"circuitLayoutId"`
	CircuitType                 *string               `json:"circuitType"`
	Direction                   *string               `json:"direction"`
	CourseLength                *float64              `json:"courseLength"`
	Turns                       *int                  `json:"turns"`
	Laps                        *int                  `json:"laps"`
	Distance                    *float64              `json:"distance"`
	QualifyingResults           []QualifyingResult    `json:"qualifyingResults"`
	SprintQualifyingResults     []QualifyingResult    `json:"sprintQualifyingResults"`
	SprintStartingGridPositions []GridPosition        `json:"sprintStartingGridPositions"`
	SprintRaceResults           []SprintResult        `json:"sprintRaceResults"`
	WarmingUpResults            []RaceResult          `json:"warmingUpResults"`
	StartingGridPositions       []GridPosition        `json:"startingGridPositions"`
	RaceResults                 []RaceResult          `json:"raceResults"`
	FastestLaps                 []FastestLap          `json:"fastestLaps"`
	PitStops                    []PitStop             `json:"pitStops"`
	DriverOfTheDayResults       []DriverOfTheDay      `json:"driverOfTheDayResults"`
	DriverStandings             []DriverStanding      `json:"driverStandings"`
	ConstructorStandings        []ConstructorStanding `json:"constructorStandings"`
}

var dataKeys = []string{"drivers", "constructors", "chassis", "engineManufacturers", "engines", "tyreManufacturers", "entrants", "circuits", "grandsPrix", "seasons", "races", "continents", "countries"}

func fastSplitTopLevel(raw []byte) (map[string][]byte, bool) {
	type kp struct {
		key      string
		keyStart int
		valStart int
	}
	positions := make([]kp, 0, len(dataKeys))
	cursor := 0
	for _, k := range dataKeys {
		pat := []byte(`"` + k + `":`)
		idx := bytes.Index(raw[cursor:], pat)
		if idx < 0 {
			return nil, false
		}
		ks := cursor + idx
		vs := ks + len(pat)
		positions = append(positions, kp{k, ks, vs})
		cursor = vs
	}
	out := make(map[string][]byte, len(positions))
	lastBrace := bytes.LastIndexByte(raw, '}')
	if lastBrace < 0 {
		return nil, false
	}
	for i, p := range positions {
		start := p.valStart
		var end int
		if i+1 < len(positions) {
			end = positions[i+1].keyStart
			// remove separating comma and trailing whitespace before next key
			j := end - 1
			for j >= start && (raw[j] == ' ' || raw[j] == '\n' || raw[j] == '\r' || raw[j] == '\t') {
				j--
			}
			if j >= start && raw[j] == ',' {
				j--
			}
			end = j + 1
		} else {
			end = lastBrace
		}
		for start < end && (raw[start] == ' ' || raw[start] == '\n' || raw[start] == '\r' || raw[start] == '\t') {
			start++
		}
		for end > start && (raw[end-1] == ' ' || raw[end-1] == '\n' || raw[end-1] == '\r' || raw[end-1] == '\t') {
			end--
		}
		if end <= start || raw[start] != '[' || raw[end-1] != ']' {
			return nil, false
		}
		out[p.key] = raw[start:end]
	}
	return out, true
}

func splitTopLevelObject(raw []byte) (map[string][]byte, error) {
	out := make(map[string][]byte, 16)
	n := len(raw)
	i := 0
	skipWS := func() {
		for i < n && (raw[i] == ' ' || raw[i] == '\n' || raw[i] == '\r' || raw[i] == '\t') {
			i++
		}
	}
	skipWS()
	if i >= n || raw[i] != '{' {
		return nil, fmt.Errorf("expected top-level object")
	}
	i++
	for {
		skipWS()
		if i >= n {
			return nil, fmt.Errorf("unexpected end of JSON")
		}
		if raw[i] == '}' {
			i++
			return out, nil
		}
		if raw[i] != '"' {
			return nil, fmt.Errorf("expected key at %d", i)
		}
		keyStart := i
		i++
		esc := false
		for i < n {
			c := raw[i]
			if esc {
				esc = false
			} else if c == '\\' {
				esc = true
			} else if c == '"' {
				i++
				break
			}
			i++
		}
		keyEnd := i
		skipWS()
		if i >= n || raw[i] != ':' {
			return nil, fmt.Errorf("expected colon at %d", i)
		}
		i++
		skipWS()
		start := i
		depth := 0
		inStr := false
		esc = false
		for i < n {
			c := raw[i]
			if inStr {
				if esc {
					esc = false
				} else if c == '\\' {
					esc = true
				} else if c == '"' {
					inStr = false
				}
				i++
				continue
			}
			switch c {
			case '"':
				inStr = true
				i++
			case '{', '[':
				depth++
				i++
			case '}', ']':
				if depth == 0 {
					goto valueDone
				}
				depth--
				i++
				if depth == 0 {
					goto valueDone
				}
			case ',':
				if depth == 0 {
					goto valueDone
				}
				i++
			default:
				i++
			}
		}
	valueDone:
		if i == start {
			return nil, fmt.Errorf("empty value")
		}
		var key string
		if err := stdjson.Unmarshal(raw[keyStart:keyEnd], &key); err != nil {
			return nil, err
		}
		out[key] = raw[start:i]
		skipWS()
		if i < n && raw[i] == ',' {
			i++
			continue
		}
		if i < n && raw[i] == '}' {
			i++
			return out, nil
		}
		return nil, fmt.Errorf("expected comma or end at %d", i)
	}
}

func skipJSONString(buf []byte, i int) (int, error) {
	if i >= len(buf) || buf[i] != '"' {
		return 0, fmt.Errorf("expected string at %d", i)
	}
	i++
	n := len(buf)
	for {
		j := bytes.IndexByte(buf[i:], '"')
		if j < 0 {
			return 0, fmt.Errorf("unterminated string")
		}
		k := i + j
		bs := 0
		for m := k - 1; m >= i && buf[m] == '\\'; m-- {
			bs++
		}
		i = k + 1
		if bs%2 == 0 {
			return i, nil
		}
		if i >= n {
			return 0, fmt.Errorf("unterminated string")
		}
	}
}

func decodeArray[T any](buf []byte, parallel bool) ([]T, error) {
	if !parallel {
		var out []T
		if err := fastJSON.UnmarshalFromString(unsafe.String(unsafe.SliceData(buf), len(buf)), &out); err != nil {
			return nil, err
		}
		return out, nil
	}
	return decodeArrayStream[T](buf)
}

func decodeArrayStream[T any](buf []byte) ([]T, error) {
	n := len(buf)
	i := 0
	skipWS := func() {
		for i < n && (buf[i] == ' ' || buf[i] == '\n' || buf[i] == '\r' || buf[i] == '\t') {
			i++
		}
	}
	skipWS()
	if i >= n || buf[i] != '[' {
		return nil, fmt.Errorf("expected array")
	}
	i++
	skipWS()
	if i < n && buf[i] == ']' {
		return []T{}, nil
	}
	type chunkJob struct {
		idx   int
		first int
		last  int
	}
	type chunkResult struct {
		idx  int
		part []T
		err  error
	}
	workers := runtime.NumCPU()
	if workers < 1 {
		workers = 1
	}
	jobs := make(chan chunkJob, workers*2)
	results := make(chan chunkResult, workers*4)
	errCh := make(chan error, 1)
	go func() {
		// producer scans element boundaries and emits chunks as soon as they are ready
		ci := 0
		chunkFirst := -1
		chunkLast := -1
		chunkBytes := 0
		count := 0
		flush := func() error {
			if chunkFirst < 0 {
				return nil
			}
			select {
			case jobs <- chunkJob{idx: ci, first: chunkFirst, last: chunkLast}:
				ci++
				chunkFirst, chunkLast, chunkBytes, count = -1, -1, 0, 0
				return nil
			case <-errCh:
				return fmt.Errorf("stopped")
			}
		}
		for {
			skipWS()
			if i >= n {
				errCh <- fmt.Errorf("unexpected end of array")
				close(jobs)
				return
			}
			if buf[i] == ']' {
				if err := flush(); err != nil {
					close(jobs)
					return
				}
				close(jobs)
				return
			}
			start := i
			depth := 0
			for i < n {
				c := buf[i]
				if c == '"' {
					ni, err := skipJSONString(buf, i)
					if err != nil {
						errCh <- err
						close(jobs)
						return
					}
					i = ni
					continue
				}
				switch c {
				case '{', '[':
					depth++
					i++
				case '}', ']':
					if depth == 0 {
						goto elemDone
					}
					depth--
					i++
					if depth == 0 {
						goto elemDone
					}
				case ',':
					if depth == 0 {
						goto elemDone
					}
					i++
				default:
					i++
				}
			}
		elemDone:
			if i == start {
				errCh <- fmt.Errorf("empty array element")
				close(jobs)
				return
			}
			if chunkFirst < 0 {
				chunkFirst = start
			}
			chunkLast = i
			chunkBytes += i - start
			count++
			skipWS()
			if i < n && buf[i] == ',' {
				i++
			} else if i < n && buf[i] == ']' {
				if err := flush(); err != nil {
					close(jobs)
					return
				}
				i++
				close(jobs)
				return
			} else {
				errCh <- fmt.Errorf("expected comma or end of array")
				close(jobs)
				return
			}
			if chunkBytes >= 2<<20 || count >= 128 {
				if err := flush(); err != nil {
					close(jobs)
					return
				}
			}
		}
	}()
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := range jobs {
				body := buf[j.first:j.last]
				cb := make([]byte, len(body)+2)
				cb[0] = '['
				copy(cb[1:], body)
				cb[len(cb)-1] = ']'
				var part []T
				err := fastJSON.UnmarshalFromString(unsafe.String(unsafe.SliceData(cb), len(cb)), &part)
				results <- chunkResult{idx: j.idx, part: part, err: err}
			}
		}()
	}
	go func() {
		wg.Wait()
		close(results)
	}()
	type ordered struct {
		idx  int
		part []T
	}
	var parts []ordered
	var firstErr error
	for r := range results {
		if r.err != nil && firstErr == nil {
			firstErr = r.err
		}
		if r.err == nil {
			parts = append(parts, ordered{r.idx, r.part})
		}
	}
	select {
	case e := <-errCh:
		if firstErr == nil {
			firstErr = e
		}
	default:
	}
	if firstErr != nil {
		return nil, firstErr
	}
	sort.Slice(parts, func(a, b int) bool { return parts[a].idx < parts[b].idx })
	total := 0
	for _, p := range parts {
		total += len(p.part)
	}
	out := make([]T, 0, total)
	for _, p := range parts {
		out = append(out, p.part...)
	}
	return out, nil
}

func decodeData(raw []byte) (Data, error) {
	var data Data
	vals, ok := fastSplitTopLevel(raw)
	if !ok {
		var err error
		vals, err = splitTopLevelObject(raw)
		if err != nil {
			return data, err
		}
	}
	if rv, ok := vals["races"]; ok {
		o, e := decodeArray[Race](rv, true)
		if e != nil {
			return data, fmt.Errorf("races: %w", e)
		}
		data.Races = o
	}
	var wg sync.WaitGroup
	errs := make(chan error, 16)
	run := func(key string, fn func([]byte) error) {
		v, ok := vals[key]
		if !ok {
			return
		}
		wg.Add(1)
		go func() {
			defer wg.Done()
			t0 := time.Now()
			err := fn(v)
			if os.Getenv("F1DBPREP_PROFILE") == "1" {
				fmt.Fprintf(os.Stderr, "  decodeKey %s=%s len=%d\n", key, time.Since(t0), len(v))
			}
			if err != nil {
				errs <- fmt.Errorf("%s: %w", key, err)
			}
		}()
	}
	big := func(v []byte) bool { return false }
	run("drivers", func(v []byte) error { o, e := decodeArray[Driver](v, big(v)); data.Drivers = o; return e })
	run("constructors", func(v []byte) error { o, e := decodeArray[Constructor](v, big(v)); data.Constructors = o; return e })
	run("chassis", func(v []byte) error { o, e := decodeArray[Chassis](v, big(v)); data.Chassis = o; return e })
	run("engineManufacturers", func(v []byte) error {
		o, e := decodeArray[EngineManufacturer](v, big(v))
		data.EngineManufacturers = o
		return e
	})
	run("engines", func(v []byte) error { o, e := decodeArray[Engine](v, big(v)); data.Engines = o; return e })
	run("tyreManufacturers", func(v []byte) error {
		o, e := decodeArray[TyreManufacturer](v, big(v))
		data.TyreManufacturers = o
		return e
	})
	run("entrants", func(v []byte) error { o, e := decodeArray[Entrant](v, big(v)); data.Entrants = o; return e })
	run("circuits", func(v []byte) error { o, e := decodeArray[Circuit](v, big(v)); data.Circuits = o; return e })
	run("grandsPrix", func(v []byte) error { o, e := decodeArray[GrandPrix](v, big(v)); data.GrandsPrix = o; return e })
	run("seasons", func(v []byte) error { o, e := decodeArray[Season](v, big(v)); data.Seasons = o; return e })
	run("continents", func(v []byte) error { o, e := decodeArray[any](v, false); data.Continents = o; return e })
	run("countries", func(v []byte) error { o, e := decodeArray[Country](v, false); data.Countries = o; return e })
	wg.Wait()
	close(errs)
	for e := range errs {
		return data, e
	}
	return data, nil
}

type Data struct {
	Drivers             []Driver             `json:"drivers"`
	Constructors        []Constructor        `json:"constructors"`
	Chassis             []Chassis            `json:"chassis"`
	EngineManufacturers []EngineManufacturer `json:"engineManufacturers"`
	Engines             []Engine             `json:"engines"`
	TyreManufacturers   []TyreManufacturer   `json:"tyreManufacturers"`
	Entrants            []Entrant            `json:"entrants"`
	Circuits            []Circuit            `json:"circuits"`
	GrandsPrix          []GrandPrix          `json:"grandsPrix"`
	Seasons             []Season             `json:"seasons"`
	Races               []Race               `json:"races"`
	Continents          []any                `json:"continents"`
	Countries           []Country            `json:"countries"`
}

func obj(kv ...any) map[string]any {
	m := make(map[string]any, len(kv)/2)
	for i := 0; i < len(kv)-1; i += 2 {
		m[kv[i].(string)] = kv[i+1]
	}
	return m
}

func escJSONLD(v any) string {
	var buf bytes.Buffer
	enc := stdjson.NewEncoder(&buf)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(v); err != nil {
		panic(err)
	}
	return strings.ReplaceAll(strings.TrimSuffix(buf.String(), "\n"), "<", "\\u003c")
}

func arr(vals ...any) []any { return vals }

func sp(s string) *string   { return &s }
func ip(i int) *int         { return &i }
func fp(f float64) *float64 { return &f }
func bp(b bool) *bool       { return &b }

func strVal(p *string) any {
	if p == nil {
		return nil
	}
	return *p
}
func intVal(p *int) any {
	if p == nil {
		return nil
	}
	return *p
}
func floatVal(p *float64) any {
	if p == nil {
		return nil
	}
	return *p
}
func boolVal(p *bool) any {
	if p == nil {
		return nil
	}
	return *p
}

func writeIfChangedFast(path string, data []byte) (bool, error) {
	if old, err := os.ReadFile(path); err == nil && bytes.Equal(old, data) {
		return false, nil
	}
	if err := os.WriteFile(path, data, 0o644); err != nil {
		return false, err
	}
	return true, nil
}

func writeIfChangedFastPath(path string, data []byte) (bool, error) {
	if old, err := os.ReadFile(path); err == nil && bytes.Equal(old, data) {
		return false, nil
	}
	if err := os.WriteFile(path, data, 0o644); err != nil {
		if mkErr := os.MkdirAll(filepath.Dir(path), 0o755); mkErr != nil {
			return false, mkErr
		}
		if err := os.WriteFile(path, data, 0o644); err != nil {
			return false, err
		}
	}
	return true, nil
}

func writeIfChanged(path string, data []byte) (bool, error) {
	if old, err := os.ReadFile(path); err == nil && string(old) == string(data) {
		return false, nil
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return false, err
	}
	tmp := filepath.Join(filepath.Dir(path), "."+filepath.Base(path)+".tmp"+strconv.Itoa(os.Getpid()))
	if err := os.WriteFile(tmp, data, 0o644); err != nil {
		return false, err
	}
	if err := os.Rename(tmp, path); err != nil {
		return false, err
	}
	return true, nil
}

func sha1hex(b []byte) string {
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}

var _ = time.Now
var _ = fmt.Sprintf
var _ = strings.TrimSpace
var _ = sha1hex

type Page struct {
	Name     string
	Rich     map[string]any
	Kind     string
	Template string
}

type Builder struct {
	data                   Data
	mode                   string
	release                string
	root                   string
	drivers                map[string]*Driver
	constructors           map[string]*Constructor
	circuits               map[string]*Circuit
	gps                    map[string]*GrandPrix
	engines                map[string]*Engine
	emfs                   map[string]*EngineManufacturer
	tmfs                   map[string]*TyreManufacturer
	countries              map[string]*Country
	seasons                []*Season
	races                  []*Race
	racesByYear            map[int][]*Race
	driverYearConstructors map[string]map[int]map[string]bool
	constructorYearEngines map[string]map[int]map[string]bool
	driverYearStats        map[string]map[int]*SeasonDriver
	constructorYearStats   map[string]map[int]*SeasonConstructor
	emYearStats            map[string]map[int]*SeasonEM
	tmYearStats            map[string]map[int]*SeasonTM
	raceSummaries          map[int]map[string]any
	driverWins             map[string][]map[string]any
	constructorWins        map[string][]map[string]any
	circuitRaces           map[string][]map[string]any
	gpEditions             map[string][]map[string]any
	pages                  []Page
	driverRows             []map[string]any
	constructorRows        []map[string]any
	circuitRows            []map[string]any
	gpRows                 []map[string]any
	engineRows             []map[string]any
	emRows                 []map[string]any
	tmRows                 []map[string]any
	dl                     []map[string]any
	cl                     []map[string]any
	el                     []map[string]any
	counts                 map[string]any
	entries                []any
	recentRaces            []map[string]any
	latestRaces            []map[string]any
	latestSeason           *Season
	latestChamp            any
	latestCC               any
	latestInfo             map[string]any
}

func newBuilder(d Data, mode, release, root string) *Builder {
	b := &Builder{data: d, mode: mode, release: release, root: root}
	b.drivers = map[string]*Driver{}
	for i := range d.Drivers {
		b.drivers[d.Drivers[i].ID] = &d.Drivers[i]
	}
	b.constructors = map[string]*Constructor{}
	for i := range d.Constructors {
		b.constructors[d.Constructors[i].ID] = &d.Constructors[i]
	}
	b.circuits = map[string]*Circuit{}
	for i := range d.Circuits {
		b.circuits[d.Circuits[i].ID] = &d.Circuits[i]
	}
	b.gps = map[string]*GrandPrix{}
	for i := range d.GrandsPrix {
		b.gps[d.GrandsPrix[i].ID] = &d.GrandsPrix[i]
	}
	b.engines = map[string]*Engine{}
	for i := range d.Engines {
		b.engines[d.Engines[i].ID] = &d.Engines[i]
	}
	b.emfs = map[string]*EngineManufacturer{}
	for i := range d.EngineManufacturers {
		b.emfs[d.EngineManufacturers[i].ID] = &d.EngineManufacturers[i]
	}
	b.tmfs = map[string]*TyreManufacturer{}
	for i := range d.TyreManufacturers {
		b.tmfs[d.TyreManufacturers[i].ID] = &d.TyreManufacturers[i]
	}
	b.countries = map[string]*Country{}
	for i := range d.Countries {
		b.countries[d.Countries[i].ID] = &d.Countries[i]
	}
	b.seasons = make([]*Season, len(d.Seasons))
	for i := range d.Seasons {
		b.seasons[i] = &d.Seasons[i]
	}
	sort.SliceStable(b.seasons, func(i, j int) bool { return b.seasons[i].Year < b.seasons[j].Year })
	b.races = make([]*Race, len(d.Races))
	for i := range d.Races {
		b.races[i] = &d.Races[i]
	}
	sort.SliceStable(b.races, func(i, j int) bool {
		if b.races[i].Year != b.races[j].Year {
			return b.races[i].Year < b.races[j].Year
		}
		return b.races[i].Round < b.races[j].Round
	})
	b.racesByYear = map[int][]*Race{}
	for _, r := range b.races {
		b.racesByYear[r.Year] = append(b.racesByYear[r.Year], r)
	}
	b.driverYearConstructors = map[string]map[int]map[string]bool{}
	b.constructorYearEngines = map[string]map[int]map[string]bool{}
	b.driverYearStats = map[string]map[int]*SeasonDriver{}
	b.constructorYearStats = map[string]map[int]*SeasonConstructor{}
	b.emYearStats = map[string]map[int]*SeasonEM{}
	b.tmYearStats = map[string]map[int]*SeasonTM{}
	b.raceSummaries = map[int]map[string]any{}
	b.driverWins = map[string][]map[string]any{}
	b.constructorWins = map[string][]map[string]any{}
	b.circuitRaces = map[string][]map[string]any{}
	b.gpEditions = map[string][]map[string]any{}
	return b
}

func (b *Builder) dname(id string) string {
	if d, ok := b.drivers[id]; ok && d.Name != "" {
		return d.Name
	}
	return id
}
func (b *Builder) cname(id string) string {
	if c, ok := b.constructors[id]; ok && c.Name != "" {
		return c.Name
	}
	return id
}
func (b *Builder) circuitName(id string) string {
	if c, ok := b.circuits[id]; ok {
		if c.FullName != "" {
			return c.FullName
		}
		if c.Name != "" {
			return c.Name
		}
	}
	return id
}
func (b *Builder) gpName(id string) string {
	if g, ok := b.gps[id]; ok && g.Name != "" {
		return g.Name
	}
	return id
}
func (b *Builder) engineNames(ids []string) []string {
	names := make([]string, 0, len(ids))
	for _, e := range ids {
		if n := b.emName(e); n != "" {
			names = append(names, n)
		}
	}
	sort.Strings(names)
	return names
}

func (b *Builder) emName(id string) string {
	if e, ok := b.emfs[id]; ok && e.Name != "" {
		return e.Name
	}
	return id
}
func (b *Builder) tmName(id string) string {
	if t, ok := b.tmfs[id]; ok && t.Name != "" {
		return t.Name
	}
	return id
}
func (b *Builder) countryName(id *string) string {
	if id == nil {
		return ""
	}
	if c, ok := b.countries[*id]; ok {
		return c.Name
	}
	return ""
}

func posText(p *string, n *int) any {
	if p != nil && *p != "" {
		return *p
	}
	if n != nil {
		return *n
	}
	return nil
}

func addSet(m map[string]map[int]map[string]bool, key string, year int, v string) {
	if v == "" {
		return
	}
	if m[key] == nil {
		m[key] = map[int]map[string]bool{}
	}
	if m[key][year] == nil {
		m[key][year] = map[string]bool{}
	}
	m[key][year][v] = true
}

func (b *Builder) prepareIndexes() {
	for _, s := range b.seasons {
		y := s.Year
		for i := range s.Drivers {
			row := &s.Drivers[i]
			if b.driverYearStats[row.DriverID] == nil {
				b.driverYearStats[row.DriverID] = map[int]*SeasonDriver{}
			}
			b.driverYearStats[row.DriverID][y] = row
		}
		for i := range s.Constructors {
			row := &s.Constructors[i]
			if b.constructorYearStats[row.ConstructorID] == nil {
				b.constructorYearStats[row.ConstructorID] = map[int]*SeasonConstructor{}
			}
			b.constructorYearStats[row.ConstructorID][y] = row
		}
		for i := range s.EngineManufacturers {
			row := &s.EngineManufacturers[i]
			if b.emYearStats[row.EngineManufacturerID] == nil {
				b.emYearStats[row.EngineManufacturerID] = map[int]*SeasonEM{}
			}
			b.emYearStats[row.EngineManufacturerID][y] = row
		}
		for i := range s.TyreManufacturers {
			row := &s.TyreManufacturers[i]
			if b.tmYearStats[row.TyreManufacturerID] == nil {
				b.tmYearStats[row.TyreManufacturerID] = map[int]*SeasonTM{}
			}
			b.tmYearStats[row.TyreManufacturerID][y] = row
		}
		for ei := range s.Entrants {
			for ci := range s.Entrants[ei].Constructors {
				con := &s.Entrants[ei].Constructors[ci]
				if con.EngineManufacturerID != nil {
					addSet(b.constructorYearEngines, con.ConstructorID, y, *con.EngineManufacturerID)
				}
				for di := range con.Drivers {
					addSet(b.driverYearConstructors, con.Drivers[di].DriverID, y, con.ConstructorID)
				}
			}
		}
	}
	for _, r := range b.races {
		for _, row := range r.RaceResults {
			if b.driverYearConstructors[row.DriverID] == nil || len(b.driverYearConstructors[row.DriverID][r.Year]) == 0 {
				addSet(b.driverYearConstructors, row.DriverID, r.Year, row.ConstructorID)
			}
		}
	}
}

func (b *Builder) raceSummary(r *Race) map[string]any {
	slug := fmt.Sprintf("%d-%02d-%s", r.Year, r.Round, r.GrandPrixID)
	var winner any = nil
	var pole any = nil
	for i := range r.RaceResults {
		x := &r.RaceResults[i]
		if x.PositionNumber != nil && *x.PositionNumber == 1 {
			winner = map[string]any{"driver": b.dname(x.DriverID), "driver_id": x.DriverID, "constructor": b.cname(x.ConstructorID), "constructor_id": x.ConstructorID}
			break
		}
	}
	for i := range r.QualifyingResults {
		x := &r.QualifyingResults[i]
		if x.PositionNumber != nil && *x.PositionNumber == 1 {
			pole = map[string]any{"driver": b.dname(x.DriverID), "driver_id": x.DriverID}
			break
		}
	}
	official := ""
	if r.OfficialName != nil {
		official = *r.OfficialName
	}
	name := official
	if name == "" {
		name = b.gpName(r.GrandPrixID)
	}
	cpath := ""
	if c, ok := b.circuits[r.CircuitID]; ok && c.CountryID != nil {
		cpath = b.countryName(c.CountryID)
	}
	return map[string]any{
		"year": r.Year, "round": r.Round, "slug": slug, "name": name,
		"grand_prix": b.gpName(r.GrandPrixID), "grand_prix_id": r.GrandPrixID,
		"circuit": b.circuitName(r.CircuitID), "circuit_id": r.CircuitID,
		"country": cpath, "date": r.Date, "winner": winner, "pole": pole,
		"has_results": len(r.RaceResults) > 0, "url": "/races/" + slug + "/",
	}
}

func (b *Builder) buildBaseIndexes() {
	for _, r := range b.races {
		rs := b.raceSummary(r)
		b.raceSummaries[r.ID] = rs
		b.circuitRaces[r.CircuitID] = append(b.circuitRaces[r.CircuitID], rs)
		b.gpEditions[r.GrandPrixID] = append(b.gpEditions[r.GrandPrixID], rs)
		for i := range r.RaceResults {
			row := &r.RaceResults[i]
			if row.PositionNumber != nil && *row.PositionNumber == 1 {
				w := map[string]any{"year": rs["year"], "round": rs["round"], "grand_prix": rs["grand_prix"], "circuit": rs["circuit"], "date": rs["date"], "url": rs["url"]}
				b.driverWins[row.DriverID] = append(b.driverWins[row.DriverID], w)
				b.constructorWins[row.ConstructorID] = append(b.constructorWins[row.ConstructorID], w)
			}
		}
	}
	for id := range b.driverWins {
		sort.SliceStable(b.driverWins[id], func(i, j int) bool {
			a, c := b.driverWins[id][i], b.driverWins[id][j]
			ay, cy := a["year"].(int), c["year"].(int)
			if ay != cy {
				return ay < cy
			}
			return a["round"].(int) < c["round"].(int)
		})
	}
	for id := range b.constructorWins {
		sort.SliceStable(b.constructorWins[id], func(i, j int) bool {
			a, c := b.constructorWins[id][i], b.constructorWins[id][j]
			ay, cy := a["year"].(int), c["year"].(int)
			if ay != cy {
				return ay < cy
			}
			return a["round"].(int) < c["round"].(int)
		})
	}
}

func (b *Builder) seasonChampion(s *Season) (any, any) {
	var d any = nil
	var c any = nil
	for i := range s.DriverStandings {
		x := &s.DriverStandings[i]
		if x.PositionNumber != nil && *x.PositionNumber == 1 {
			d = b.dname(x.DriverID)
			break
		}
	}
	for i := range s.ConstructorStandings {
		x := &s.ConstructorStandings[i]
		if x.PositionNumber != nil && *x.PositionNumber == 1 {
			c = b.cname(x.ConstructorID)
			break
		}
	}
	return d, c
}

func sortedStrings(m map[string]bool) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}

func (b *Builder) driverSeasons(did string) []any {
	years := make([]int, 0)
	for y := range b.driverYearStats[did] {
		years = append(years, y)
	}
	sort.Ints(years)
	out := make([]any, 0, len(years))
	for _, y := range years {
		st := b.driverYearStats[did][y]
		teams := []any{}
		cids := sortedStrings(b.driverYearConstructors[did][y])
		for _, c := range cids {
			if n := b.cname(c); n != "" {
				teams = append(teams, n)
			}
		}
		out = append(out, map[string]any{
			"year": y, "position": posText(st.PositionText, st.PositionNumber),
			"points": st.TotalPoints, "wins": st.TotalRaceWins, "podiums": st.TotalPodiums,
			"starts": st.TotalRaceStarts, "entries": st.TotalRaceEntries, "poles": st.TotalPolePositions,
			"fastest_laps": st.TotalFastestLaps, "constructors": teams,
			"url": fmt.Sprintf("/seasons/%d/", y), "standings_url": fmt.Sprintf("/standings/%d/", y),
		})
	}
	return out
}

func (b *Builder) constructorSeasons(cid string) []any {
	years := make([]int, 0)
	for y := range b.constructorYearStats[cid] {
		years = append(years, y)
	}
	sort.Ints(years)
	out := make([]any, 0, len(years))
	for _, y := range years {
		st := b.constructorYearStats[cid][y]
		engs := make([]any, 0)
		for _, n := range b.engineNames(sortedStrings(b.constructorYearEngines[cid][y])) {
			engs = append(engs, n)
		}
		out = append(out, map[string]any{
			"year": y, "position": posText(st.PositionText, st.PositionNumber),
			"points": st.TotalPoints, "wins": st.TotalRaceWins, "podiums": st.TotalPodiums,
			"starts": st.TotalRaceStarts, "entries": st.TotalRaceEntries, "poles": st.TotalPolePositions,
			"fastest_laps": st.TotalFastestLaps, "engines": engs, "url": fmt.Sprintf("/seasons/%d/", y),
		})
	}
	return out
}

func crumb(label, url string) map[string]any { return map[string]any{"label": label, "url": url} }
func crumbs(items ...map[string]any) []any {
	out := make([]any, len(items))
	for i, x := range items {
		out[i] = x
	}
	return out
}

var templateMap = map[string]string{
	"home": "templates/home.html", "seasons": "templates/seasons.html", "season": "templates/season.html",
	"standings": "templates/standings.html", "standings_index": "templates/standings_index.html",
	"drivers": "templates/drivers.html", "driver": "templates/driver.html",
	"constructors": "templates/constructors.html", "constructor": "templates/constructor.html",
	"circuits": "templates/circuits.html", "circuit": "templates/circuit.html",
	"grands_prix": "templates/grands_prix.html", "grand_prix": "templates/grand_prix.html",
	"races": "templates/races.html", "race": "templates/race.html",
	"engines": "templates/engines.html", "engine": "templates/engine.html",
	"engine_manufacturers": "templates/engine_manufacturers.html", "engine_manufacturer": "templates/engine_manufacturer.html",
	"tyre_manufacturers": "templates/tyre_manufacturers.html", "tyre_manufacturer": "templates/tyre_manufacturer.html",
	"records": "templates/records.html", "search": "templates/search.html",
}

func (b *Builder) addPage(kind, name, title, description string, extra map[string]any, template string) {
	if b.mode == "agent" {
		template = "templates/page.html"
	}
	if template == "" {
		template = templateMap[kind]
	}
	d := map[string]any{"kind": kind, "title": title, "description": description,
		"path": func() string {
			if name == "/" {
				return "/"
			}
			return "/" + name
		}(),
		"template": template, "breadcrumbs": []any{}, "jsonld": ""}
	for k, v := range extra {
		d[k] = v
	}
	b.pages = append(b.pages, Page{Name: name, Rich: d, Kind: kind, Template: template})
}

func (b *Builder) leaderboard(items []map[string]any, field string, label bool, urlFn func(id string) string, nameKey string) []any {
	type pair struct {
		id, name string
		val      float64
	}
	var rows []pair
	for _, x := range items {
		v, _ := x[field].(float64)
		id, _ := x["id"].(string)
		name, _ := x[nameKey].(string)
		if v > 0 {
			rows = append(rows, pair{id, name, v})
		}
	}
	sort.SliceStable(rows, func(i, j int) bool {
		if rows[i].val != rows[j].val {
			return rows[i].val > rows[j].val
		}
		if rows[i].id != rows[j].id {
			return rows[i].id < rows[j].id
		}
		return rows[i].name < rows[j].name
	})
	if len(rows) > 10 {
		rows = rows[:10]
	}
	out := make([]any, 0, len(rows))
	for _, r := range rows {
		out = append(out, map[string]any{"name": r.name, "id": r.id, "value": r.val, "url": urlFn(r.id)})
	}
	return out
}

func num(v any) float64 {
	switch x := v.(type) {
	case float64:
		return x
	case int:
		return float64(x)
	case int64:
		return float64(x)
	}
	return 0
}

func (b *Builder) buildCountsAndHome() {
	d := &b.data
	counts := map[string]any{
		"seasons": len(d.Seasons), "drivers": len(d.Drivers), "constructors": len(d.Constructors),
		"chassis": len(d.Chassis), "engine_manufacturers": len(d.EngineManufacturers),
		"engines": len(d.Engines), "tyre_manufacturers": len(d.TyreManufacturers),
		"entrants": len(d.Entrants), "circuits": len(d.Circuits), "grands_prix": len(d.GrandsPrix),
		"races": len(d.Races), "countries": len(d.Countries), "continents": len(d.Continents),
	}
	var raceResults, qualifying, sprint, pitStops, grids, fastest, dsEntries, csEntries, raceDS, raceCS int
	for _, r := range b.races {
		raceResults += len(r.RaceResults)
		qualifying += len(r.QualifyingResults)
		sprint += len(r.SprintRaceResults)
		pitStops += len(r.PitStops)
		grids += len(r.StartingGridPositions)
		fastest += len(r.FastestLaps)
		raceDS += len(r.DriverStandings)
		raceCS += len(r.ConstructorStandings)
	}
	for _, s := range b.seasons {
		dsEntries += len(s.DriverStandings)
		csEntries += len(s.ConstructorStandings)
	}
	counts["race_results"] = raceResults
	counts["qualifying_results"] = qualifying
	counts["sprint_results"] = sprint
	counts["pit_stops"] = pitStops
	counts["starting_grid_positions"] = grids
	counts["fastest_laps"] = fastest
	counts["driver_standings_entries"] = dsEntries
	counts["constructor_standings_entries"] = csEntries
	counts["race_driver_standings_entries"] = raceDS
	counts["race_constructor_standings_entries"] = raceCS
	b.counts = counts
	latest := b.seasons[len(b.seasons)-1]
	b.latestSeason = latest
	b.latestChamp, b.latestCC = b.seasonChampion(latest)
	var latestDS []any
	ds := append([]DriverStanding(nil), latest.DriverStandings...)
	sort.SliceStable(ds, func(i, j int) bool { return ds[i].PositionDisplayOrder < ds[j].PositionDisplayOrder })
	for i := range ds {
		if i >= 10 {
			break
		}
		x := &ds[i]
		latestDS = append(latestDS, map[string]any{"position": x.PositionDisplayOrder, "driver": b.dname(x.DriverID), "driver_id": x.DriverID,
			"points": x.Points, "championship_won": boolVal(x.ChampionshipWon), "url": "/drivers/" + x.DriverID + "/"})
	}
	var latestCS []any
	cs := append([]ConstructorStanding(nil), latest.ConstructorStandings...)
	sort.SliceStable(cs, func(i, j int) bool { return cs[i].PositionDisplayOrder < cs[j].PositionDisplayOrder })
	for i := range cs {
		if i >= 10 {
			break
		}
		x := &cs[i]
		eng := ""
		if x.EngineManufacturerID != nil {
			eng = b.emName(*x.EngineManufacturerID)
		}
		latestCS = append(latestCS, map[string]any{"position": x.PositionDisplayOrder, "constructor": b.cname(x.ConstructorID),
			"constructor_id": x.ConstructorID, "engine": eng, "points": x.Points, "url": "/constructors/" + x.ConstructorID + "/"})
	}
	b.latestRaces = []map[string]any{}
	for _, r := range b.racesByYear[latest.Year] {
		b.latestRaces = append(b.latestRaces, b.raceSummaries[r.ID])
	}
	b.recentRaces = []map[string]any{}
	for i := len(b.races) - 1; i >= 0 && len(b.recentRaces) < 8; i-- {
		r := b.races[i]
		if len(r.RaceResults) > 0 {
			b.recentRaces = append(b.recentRaces, b.raceSummaries[r.ID])
		}
	}
	b.latestInfo = map[string]any{"year": latest.Year, "champion": b.latestChamp, "constructor_champion": b.latestCC,
		"driver_standings": latestDS, "constructor_standings": latestCS,
		"url": fmt.Sprintf("/seasons/%d/", latest.Year), "standings_url": fmt.Sprintf("/standings/%d/", latest.Year)}
	b.addPage("home", "/", "F1DB Historical Catalogue", "Comprehensive historical Formula One catalogue built from the authentic F1DB dataset (CC BY 4.0).", map[string]any{
		"counts": counts, "release": b.release, "years": []any{b.seasons[0].Year, latest.Year},
		"latest": b.latestInfo, "driver_leaders": b.dl, "constructor_leaders": b.cl, "engine_leaders": b.el,
		"recent_races": b.recentRaces, "latest_races": b.latestRaces,
	}, "")
}

type lbRow struct {
	id, name string
	val      float64
}

func top10(rows []lbRow, urlPrefix string) []any {
	sort.SliceStable(rows, func(i, j int) bool {
		if rows[i].val != rows[j].val {
			return rows[i].val > rows[j].val
		}
		if rows[i].id != rows[j].id {
			return rows[i].id < rows[j].id
		}
		return rows[i].name < rows[j].name
	})
	if len(rows) > 10 {
		rows = rows[:10]
	}
	out := make([]any, 0, len(rows))
	for _, r := range rows {
		out = append(out, map[string]any{"name": r.name, "id": r.id, "value": r.val, "url": urlPrefix + r.id + "/"})
	}
	return out
}

func (b *Builder) buildLeaderboards() {
	var wins, champs, podiums, poles, fastest, starts, points []lbRow
	for i := range b.data.Drivers {
		x := &b.data.Drivers[i]
		if x.TotalRaceWins > 0 {
			wins = append(wins, lbRow{x.ID, x.Name, float64(x.TotalRaceWins)})
		}
		if x.TotalChampionshipWins > 0 {
			champs = append(champs, lbRow{x.ID, x.Name, float64(x.TotalChampionshipWins)})
		}
		if x.TotalPodiums > 0 {
			podiums = append(podiums, lbRow{x.ID, x.Name, float64(x.TotalPodiums)})
		}
		if x.TotalPolePositions > 0 {
			poles = append(poles, lbRow{x.ID, x.Name, float64(x.TotalPolePositions)})
		}
		if x.TotalFastestLaps > 0 {
			fastest = append(fastest, lbRow{x.ID, x.Name, float64(x.TotalFastestLaps)})
		}
		if x.TotalRaceStarts > 0 {
			starts = append(starts, lbRow{x.ID, x.Name, float64(x.TotalRaceStarts)})
		}
		if x.TotalPoints > 0 {
			points = append(points, lbRow{x.ID, x.Name, x.TotalPoints})
		}
	}
	b.dl = []map[string]any{
		{"key": "wins", "label": "Race wins", "rows": top10(wins, "/drivers/")},
		{"key": "championships", "label": "World championships", "rows": top10(champs, "/drivers/")},
		{"key": "podiums", "label": "Podiums", "rows": top10(podiums, "/drivers/")},
		{"key": "poles", "label": "Pole positions", "rows": top10(poles, "/drivers/")},
		{"key": "fastest_laps", "label": "Fastest laps", "rows": top10(fastest, "/drivers/")},
		{"key": "starts", "label": "Race starts", "rows": top10(starts, "/drivers/")},
		{"key": "points", "label": "Career points", "rows": top10(points, "/drivers/")},
	}
	var cw, cc, cp, cpol, cs []lbRow
	for i := range b.data.Constructors {
		x := &b.data.Constructors[i]
		if x.TotalRaceWins > 0 {
			cw = append(cw, lbRow{x.ID, x.Name, float64(x.TotalRaceWins)})
		}
		if x.TotalChampionshipWins > 0 {
			cc = append(cc, lbRow{x.ID, x.Name, float64(x.TotalChampionshipWins)})
		}
		if x.TotalPodiums > 0 {
			cp = append(cp, lbRow{x.ID, x.Name, float64(x.TotalPodiums)})
		}
		if x.TotalPolePositions > 0 {
			cpol = append(cpol, lbRow{x.ID, x.Name, float64(x.TotalPolePositions)})
		}
		if x.TotalRaceStarts > 0 {
			cs = append(cs, lbRow{x.ID, x.Name, float64(x.TotalRaceStarts)})
		}
	}
	b.cl = []map[string]any{
		{"key": "wins", "label": "Constructor wins", "rows": top10(cw, "/constructors/")},
		{"key": "championships", "label": "Constructor championships", "rows": top10(cc, "/constructors/")},
		{"key": "podiums", "label": "Constructor podiums", "rows": top10(cp, "/constructors/")},
		{"key": "poles", "label": "Constructor pole positions", "rows": top10(cpol, "/constructors/")},
		{"key": "starts", "label": "Constructor starts", "rows": top10(cs, "/constructors/")},
	}
	var ew, ec, es []lbRow
	for i := range b.data.EngineManufacturers {
		x := &b.data.EngineManufacturers[i]
		if x.TotalRaceWins > 0 {
			ew = append(ew, lbRow{x.ID, x.Name, float64(x.TotalRaceWins)})
		}
		if x.TotalChampionshipWins > 0 {
			ec = append(ec, lbRow{x.ID, x.Name, float64(x.TotalChampionshipWins)})
		}
		if x.TotalRaceStarts > 0 {
			es = append(es, lbRow{x.ID, x.Name, float64(x.TotalRaceStarts)})
		}
	}
	b.el = []map[string]any{
		{"key": "wins", "label": "Engine manufacturer wins", "rows": top10(ew, "/engine-manufacturers/")},
		{"key": "championships", "label": "Engine manufacturer championships", "rows": top10(ec, "/engine-manufacturers/")},
		{"key": "starts", "label": "Engine manufacturer starts", "rows": top10(es, "/engine-manufacturers/")},
	}
}

func (b *Builder) buildSeasons() {
	seasonCards := make([]any, 0, len(b.seasons))
	for i := len(b.seasons) - 1; i >= 0; i-- {
		s := b.seasons[i]
		ch, cch := b.seasonChampion(s)
		seasonCards = append(seasonCards, map[string]any{"year": s.Year, "champion": ch, "constructor_champion": cch,
			"races": len(b.racesByYear[s.Year]), "url": fmt.Sprintf("/seasons/%d/", s.Year)})
	}
	b.addPage("seasons", "seasons/", "Seasons", "All Formula One seasons in the F1DB dataset.", map[string]any{"seasons": seasonCards}, "")
	standCards := make([]any, 0, len(b.seasons))
	for i := len(b.seasons) - 1; i >= 0; i-- {
		s := b.seasons[i]
		ch, cch := b.seasonChampion(s)
		standCards = append(standCards, map[string]any{"year": s.Year, "champion": ch, "constructor_champion": cch, "url": fmt.Sprintf("/standings/%d/", s.Year)})
	}
	b.addPage("standings_index", "standings/", "Championship standings",
		"Final driver and constructor championship standings for every Formula One season in the F1DB dataset.",
		map[string]any{"seasons": standCards}, "")
	for _, s := range b.seasons {
		y := s.Year
		ch, cch := b.seasonChampion(s)
		ds := make([]any, 0, len(s.DriverStandings))
		dOrder := append([]DriverStanding(nil), s.DriverStandings...)
		sort.SliceStable(dOrder, func(i, j int) bool { return dOrder[i].PositionDisplayOrder < dOrder[j].PositionDisplayOrder })
		for i := range dOrder {
			x := &dOrder[i]
			did := x.DriverID
			st := b.driverYearStats[did][y]
			if st == nil {
				st = &SeasonDriver{}
			}
			teams := make([]any, 0)
			for _, c := range sortedStrings(b.driverYearConstructors[did][y]) {
				if n := b.cname(c); n != "" {
					teams = append(teams, n)
				}
			}
			nat := ""
			if d, ok := b.drivers[did]; ok {
				nat = b.countryName(d.NationalityCountryID)
			}
			ds = append(ds, map[string]any{"position": posText(x.PositionText, x.PositionNumber), "driver": b.dname(did), "driver_id": did,
				"nationality": nat, "constructors": teams, "points": x.Points, "wins": st.TotalRaceWins,
				"podiums": st.TotalPodiums, "starts": st.TotalRaceStarts, "championship_won": boolVal(x.ChampionshipWon),
				"url": "/drivers/" + did + "/"})
		}
		cs := make([]any, 0, len(s.ConstructorStandings))
		cOrder := append([]ConstructorStanding(nil), s.ConstructorStandings...)
		sort.SliceStable(cOrder, func(i, j int) bool { return cOrder[i].PositionDisplayOrder < cOrder[j].PositionDisplayOrder })
		for i := range cOrder {
			x := &cOrder[i]
			cid := x.ConstructorID
			st := b.constructorYearStats[cid][y]
			if st == nil {
				st = &SeasonConstructor{}
			}
			engs := b.engineNames(sortedStrings(b.constructorYearEngines[cid][y]))
			cs = append(cs, map[string]any{"position": posText(x.PositionText, x.PositionNumber), "constructor": b.cname(cid), "constructor_id": cid,
				"engine": strings.Join(engs, ", "), "points": x.Points, "wins": st.TotalRaceWins, "podiums": st.TotalPodiums,
				"starts": st.TotalRaceStarts, "championship_won": boolVal(x.ChampionshipWon), "url": "/constructors/" + cid + "/"})
		}
		entrants := make([]any, 0, len(s.Entrants))
		for ei := range s.Entrants {
			ent := &s.Entrants[ei]
			cons := make([]any, 0, len(ent.Constructors))
			for ci := range ent.Constructors {
				con := &ent.Constructors[ci]
				chassis := make([]any, 0, len(con.Chassis))
				for _, c := range con.Chassis {
					chassis = append(chassis, c.ChassisID)
				}
				engines := make([]any, 0, len(con.Engines))
				for _, e := range con.Engines {
					engines = append(engines, e.EngineID)
				}
				drivers := make([]any, 0, len(con.Drivers))
				for di := range con.Drivers {
					d := &con.Drivers[di]
					drivers = append(drivers, map[string]any{"driver": b.dname(d.DriverID), "driver_id": d.DriverID, "rounds": strVal(d.RoundsText)})
				}
				em := ""
				if con.EngineManufacturerID != nil {
					em = b.emName(*con.EngineManufacturerID)
				}
				cons = append(cons, map[string]any{"constructor": b.cname(con.ConstructorID), "constructor_id": con.ConstructorID,
					"engine_manufacturer": em, "chassis": chassis, "engines": engines, "drivers": drivers})
			}
			entrants = append(entrants, map[string]any{"entrant": ent.EntrantID, "country": b.countryName(ent.CountryID), "constructors": cons})
		}
		calendar := make([]any, 0, len(b.racesByYear[y]))
		for _, r := range b.racesByYear[y] {
			calendar = append(calendar, b.raceSummaries[r.ID])
		}
		b.addPage("season", fmt.Sprintf("seasons/%d/", y), fmt.Sprintf("%d Formula One season", y),
			fmt.Sprintf("%d Formula One season: calendar, standings, entrants and results.", y), map[string]any{
				"year": y, "champion": ch, "constructor_champion": cch, "driver_standings": ds, "constructor_standings": cs,
				"calendar": calendar, "entrants": entrants,
				"stats": map[string]any{"races": len(calendar), "drivers": len(s.Drivers), "constructors": len(s.Constructors),
					"engine_manufacturers": len(s.EngineManufacturers), "tyre_manufacturers": len(s.TyreManufacturers)},
				"standings_url": fmt.Sprintf("/standings/%d/", y),
				"breadcrumbs":   crumbs(crumb("Seasons", "/seasons/"), crumb(strconv.Itoa(y), fmt.Sprintf("/seasons/%d/", y))),
			}, "")
		b.addPage("standings", fmt.Sprintf("standings/%d/", y), fmt.Sprintf("%d Championship standings", y),
			fmt.Sprintf("Final %d Formula One driver and constructor championship standings.", y), map[string]any{
				"year": y, "driver_standings": ds, "constructor_standings": cs,
				"source_note": "Standings reflect the final classification published in this F1DB release for the season.",
				"breadcrumbs": crumbs(crumb("Standings", "/standings/"), crumb(strconv.Itoa(y), fmt.Sprintf("/standings/%d/", y))),
			}, "")
	}
}

func (b *Builder) buildDrivers() {
	ids := make([]string, 0, len(b.drivers))
	for id := range b.drivers {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	for _, did := range ids {
		x := b.drivers[did]
		years := make([]int, 0)
		for y := range b.driverYearStats[did] {
			years = append(years, y)
		}
		sort.Ints(years)
		nat := b.countryName(x.NationalityCountryID)
		dc := map[string]any{"id": did, "name": x.Name, "full_name": func() string {
			if x.FullName != "" {
				return x.FullName
			}
			return x.Name
		}(),
			"abbreviation": x.Abbreviation, "nationality": nat, "country": b.countryName(x.CountryID),
			"date_of_birth": strVal(x.DateOfBirth), "date_of_death": strVal(x.DateOfDeath), "place_of_birth": strVal(x.PlaceOfBirth),
			"gender": x.Gender, "url": "/drivers/" + did + "/"}
		stats := map[string]any{"championships": x.TotalChampionshipWins, "wins": x.TotalRaceWins, "podiums": x.TotalPodiums,
			"points": x.TotalPoints, "entries": x.TotalRaceEntries, "starts": x.TotalRaceStarts, "laps": x.TotalRaceLaps,
			"poles": x.TotalPolePositions, "fastest_laps": x.TotalFastestLaps, "sprint_starts": x.TotalSprintRaceStarts,
			"sprint_wins": x.TotalSprintRaceWins, "driver_of_the_day": x.TotalDriverOfTheDay, "grand_slams": x.TotalGrandSlams,
			"best_championship_position": intVal(x.BestChampionshipPosition), "best_race_result": intVal(x.BestRaceResult),
			"best_sprint_result": intVal(x.BestSprintRaceResult), "best_grid_position": intVal(x.BestStartingGridPosition)}
		seasonsList := b.driverSeasons(did)
		champs := make([]any, 0)
		for _, s := range seasonsList {
			sm := s.(map[string]any)
			if fmt.Sprint(sm["position"]) == "1" {
				champs = append(champs, sm["year"])
			}
		}
		wins := make([]any, 0)
		for _, w := range b.driverWins[did] {
			wins = append(wins, w)
		}
		active := ""
		if len(years) > 0 {
			active = fmt.Sprintf("%d-%d", years[0], years[len(years)-1])
		}
		b.driverRows = append(b.driverRows, map[string]any{"id": did, "name": x.Name, "abbreviation": x.Abbreviation,
			"nationality": nat, "active_years": active, "championships": x.TotalChampionshipWins, "wins": x.TotalRaceWins,
			"podiums": x.TotalPodiums, "starts": x.TotalRaceStarts, "points": x.TotalPoints, "url": "/drivers/" + did + "/"})
		jsonld := escJSONLD(obj("@context", "https://schema.org", "@type", "Person", "name", func() string {
			if x.FullName != "" {
				return x.FullName
			}
			return x.Name
		}(),
			"nationality", nat, "birthDate", strVal(x.DateOfBirth), "url", "/drivers/"+did+"/"))
		b.addPage("driver", "drivers/"+did+"/", x.Name, fmt.Sprintf("Career profile, statistics, season history and race wins of %s.", x.Name),
			map[string]any{"driver": dc, "stats": stats, "seasons": seasonsList, "championships": champs, "wins": wins,
				"family_relationships": x.FamilyRelationships,
				"breadcrumbs":          crumbs(crumb("Drivers", "/drivers/"), crumb(x.Name, "/drivers/"+did+"/")), "jsonld": jsonld}, "")
	}
	b.addPage("drivers", "drivers/", "Drivers", fmt.Sprintf("All %d drivers in the F1DB dataset.", len(b.driverRows)), map[string]any{"drivers": b.driverRows}, "")
}

func (b *Builder) buildConstructors() {
	ids := make([]string, 0, len(b.constructors))
	for id := range b.constructors {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	for _, cid := range ids {
		x := b.constructors[cid]
		years := make([]int, 0)
		for y := range b.constructorYearStats[cid] {
			years = append(years, y)
		}
		sort.Ints(years)
		prof := map[string]any{"id": cid, "name": x.Name, "full_name": func() string {
			if x.FullName != "" {
				return x.FullName
			}
			return x.Name
		}(),
			"country": b.countryName(x.CountryID), "url": "/constructors/" + cid + "/"}
		stats := map[string]any{"championships": x.TotalChampionshipWins, "wins": x.TotalRaceWins, "podiums": x.TotalPodiums,
			"points": x.TotalPoints, "entries": x.TotalRaceEntries, "starts": x.TotalRaceStarts, "laps": x.TotalRaceLaps,
			"poles": x.TotalPolePositions, "fastest_laps": x.TotalFastestLaps, "one_two_finishes": x.Total1And2Finishes,
			"sprint_starts": x.TotalSprintRaceStarts, "sprint_wins": x.TotalSprintRaceWins,
			"best_championship_position": intVal(x.BestChampionshipPosition), "best_race_result": intVal(x.BestRaceResult),
			"best_grid_position": intVal(x.BestStartingGridPosition)}
		sl := b.constructorSeasons(cid)
		champs := make([]any, 0)
		for _, s := range sl {
			sm := s.(map[string]any)
			if fmt.Sprint(sm["position"]) == "1" {
				champs = append(champs, sm["year"])
			}
		}
		type drvStat struct{ races, wins int }
		seen := map[string]*drvStat{}
		for _, r := range b.races {
			for i := range r.RaceResults {
				row := &r.RaceResults[i]
				if row.ConstructorID == cid {
					if seen[row.DriverID] == nil {
						seen[row.DriverID] = &drvStat{}
					}
					seen[row.DriverID].races++
					if row.PositionNumber != nil && *row.PositionNumber == 1 {
						seen[row.DriverID].wins++
					}
				}
			}
		}
		type pair struct {
			id string
			st *drvStat
		}
		pairs := make([]pair, 0, len(seen))
		for id, st := range seen {
			pairs = append(pairs, pair{id, st})
		}
		sort.SliceStable(pairs, func(i, j int) bool {
			if pairs[i].st.races != pairs[j].st.races {
				return pairs[i].st.races > pairs[j].st.races
			}
			return pairs[i].id < pairs[j].id
		})
		drv := make([]any, 0, len(pairs))
		for _, p := range pairs {
			drv = append(drv, map[string]any{"id": p.id, "name": b.dname(p.id), "races": p.st.races, "wins": p.st.wins, "url": "/drivers/" + p.id + "/"})
		}
		wins := make([]any, 0)
		for _, w := range b.constructorWins[cid] {
			wins = append(wins, w)
		}
		active := ""
		if len(years) > 0 {
			active = fmt.Sprintf("%d-%d", years[0], years[len(years)-1])
		}
		b.constructorRows = append(b.constructorRows, map[string]any{"id": cid, "name": x.Name, "country": prof["country"],
			"active_years": active, "championships": x.TotalChampionshipWins, "wins": x.TotalRaceWins, "podiums": x.TotalPodiums,
			"starts": x.TotalRaceStarts, "points": x.TotalPoints, "url": "/constructors/" + cid + "/"})
		jsonld := escJSONLD(obj("@context", "https://schema.org", "@type", "SportsOrganization", "name", func() string {
			if x.FullName != "" {
				return x.FullName
			}
			return x.Name
		}(), "url", "/constructors/"+cid+"/"))
		b.addPage("constructor", "constructors/"+cid+"/", x.Name, fmt.Sprintf("Profile, statistics and season history of the %s constructor.", x.Name),
			map[string]any{"constructor": prof, "stats": stats, "seasons": sl, "championships": champs, "drivers": drv, "wins": wins,
				"breadcrumbs": crumbs(crumb("Constructors", "/constructors/"), crumb(x.Name, "/constructors/"+cid+"/")), "jsonld": jsonld}, "")
	}
	b.addPage("constructors", "constructors/", "Constructors", fmt.Sprintf("All %d constructors in the F1DB dataset.", len(b.constructorRows)), map[string]any{"constructors": b.constructorRows}, "")
}

func (b *Builder) buildCircuits() {
	ids := make([]string, 0, len(b.circuits))
	for id := range b.circuits {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	svgBase := filepath.Join(b.root, "public", "assets", "circuits")
	for _, cid := range ids {
		x := b.circuits[cid]
		crs := append([]map[string]any(nil), b.circuitRaces[cid]...)
		sort.SliceStable(crs, func(i, j int) bool {
			yi, yj := crs[i]["year"].(int), crs[j]["year"].(int)
			if yi != yj {
				return yi < yj
			}
			return crs[i]["round"].(int) < crs[j]["round"].(int)
		})
		layouts := make([]any, 0, len(x.Layouts))
		for _, l := range x.Layouts {
			var svg any = nil
			if _, err := os.Stat(filepath.Join(svgBase, l.ID+".svg")); err == nil {
				svg = "/assets/circuits/" + l.ID + ".svg"
			}
			layouts = append(layouts, map[string]any{"id": l.ID, "length": l.Length, "turns": l.Turns, "effective": l.Effective, "svg": svg})
		}
		prof := map[string]any{"id": cid, "name": x.Name, "full_name": func() string {
			if x.FullName != "" {
				return x.FullName
			}
			return x.Name
		}(),
			"type":      strings.Title(strings.ToLower(strings.ReplaceAll(x.Type, "_", " "))),
			"direction": strings.Title(strings.ToLower(strings.ReplaceAll(x.Direction, "_", " "))),
			"place":     strVal(x.PlaceName), "country": b.countryName(x.CountryID), "latitude": floatVal(x.Latitude),
			"longitude": floatVal(x.Longitude), "length": floatVal(x.Length), "turns": intVal(x.Turns), "url": "/circuits/" + cid + "/"}
		wd := map[string]int{}
		wc := map[string]int{}
		for _, r := range b.races {
			if r.CircuitID != cid {
				continue
			}
			for i := range r.RaceResults {
				row := &r.RaceResults[i]
				if row.PositionNumber != nil && *row.PositionNumber == 1 {
					wd[row.DriverID]++
					wc[row.ConstructorID]++
				}
			}
		}
		topD := topCount(wd)
		topC := topCount(wc)
		md := make([]any, 0)
		for _, e := range topD {
			md = append(md, map[string]any{"name": b.dname(e.id), "id": e.id, "wins": e.n, "url": "/drivers/" + e.id + "/"})
		}
		mc := make([]any, 0)
		for _, e := range topC {
			mc = append(mc, map[string]any{"name": b.cname(e.id), "id": e.id, "wins": e.n, "url": "/constructors/" + e.id + "/"})
		}
		var first, last any = nil, nil
		if len(crs) > 0 {
			first = crs[0]["year"]
			last = crs[len(crs)-1]["year"]
		}
		stats := map[string]any{"races": len(crs), "first_year": first, "last_year": last, "most_wins_driver": md, "most_wins_constructor": mc}
		racesOut := make([]any, 0, len(crs))
		for _, r := range crs {
			racesOut = append(racesOut, map[string]any{"year": r["year"], "round": r["round"], "grand_prix": r["grand_prix"],
				"grand_prix_id": r["grand_prix_id"], "date": r["date"], "winner": r["winner"], "pole": r["pole"], "url": r["url"]})
		}
		b.circuitRows = append(b.circuitRows, map[string]any{"id": cid, "name": x.Name, "full_name": prof["full_name"],
			"place": prof["place"], "country": prof["country"], "type": prof["type"], "length": prof["length"],
			"turns": prof["turns"], "races": len(crs), "first_year": first, "last_year": last, "url": "/circuits/" + cid + "/"})
		jsonld := escJSONLD(obj("@context", "https://schema.org", "@type", "StadiumOrArena", "name", prof["full_name"], "address", prof["place"], "url", "/circuits/"+cid+"/"))
		b.addPage("circuit", "circuits/"+cid+"/", fmt.Sprint(prof["full_name"]), fmt.Sprintf("Circuit history, layout, statistics and race list for %s.", prof["full_name"]),
			map[string]any{"circuit": prof, "stats": stats, "layouts": layouts, "races": racesOut,
				"breadcrumbs": crumbs(crumb("Circuits", "/circuits/"), crumb(fmt.Sprint(prof["full_name"]), "/circuits/"+cid+"/")), "jsonld": jsonld}, "")
	}
	b.addPage("circuits", "circuits/", "Circuits", fmt.Sprintf("All %d circuits in the F1DB dataset.", len(b.circuitRows)), map[string]any{"circuits": b.circuitRows}, "")
}

type countEntry struct {
	id string
	n  int
}

func topCount(m map[string]int) []countEntry {
	out := make([]countEntry, 0, len(m))
	for id, n := range m {
		out = append(out, countEntry{id, n})
	}
	sort.SliceStable(out, func(i, j int) bool {
		if out[i].n != out[j].n {
			return out[i].n > out[j].n
		}
		return out[i].id < out[j].id
	})
	if len(out) > 5 {
		out = out[:5]
	}
	return out
}

func (b *Builder) buildGrandsPrix() {
	ids := make([]string, 0, len(b.gps))
	for id := range b.gps {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	for _, gid := range ids {
		x := b.gps[gid]
		eds := append([]map[string]any(nil), b.gpEditions[gid]...)
		sort.SliceStable(eds, func(i, j int) bool {
			yi, yj := eds[i]["year"].(int), eds[j]["year"].(int)
			if yi != yj {
				return yi < yj
			}
			return eds[i]["round"].(int) < eds[j]["round"].(int)
		})
		wd := map[string]int{}
		wc := map[string]int{}
		for _, r := range b.races {
			if r.GrandPrixID != gid {
				continue
			}
			for i := range r.RaceResults {
				row := &r.RaceResults[i]
				if row.PositionNumber != nil && *row.PositionNumber == 1 {
					wd[row.DriverID]++
					wc[row.ConstructorID]++
				}
			}
		}
		md := make([]any, 0)
		mc := make([]any, 0)
		for _, e := range topCount(wd) {
			md = append(md, map[string]any{"name": b.dname(e.id), "id": e.id, "wins": e.n, "url": "/drivers/" + e.id + "/"})
		}
		for _, e := range topCount(wc) {
			mc = append(mc, map[string]any{"name": b.cname(e.id), "id": e.id, "wins": e.n, "url": "/constructors/" + e.id + "/"})
		}
		var first, last any = nil, nil
		if len(eds) > 0 {
			first = eds[0]["year"]
			last = eds[len(eds)-1]["year"]
		}
		stats := map[string]any{"races": len(eds), "first_year": first, "last_year": last, "most_wins_driver": md, "most_wins_constructor": mc}
		prof := map[string]any{"id": gid, "name": x.Name, "full_name": func() string {
			if x.FullName != "" {
				return x.FullName
			}
			return x.Name
		}(),
			"short_name": strVal(x.ShortName), "abbreviation": strVal(x.Abbreviation), "country": b.countryName(x.CountryID), "url": "/grands-prix/" + gid + "/"}
		b.gpRows = append(b.gpRows, map[string]any{"id": gid, "name": x.Name, "full_name": prof["full_name"], "country": prof["country"],
			"races": len(eds), "first_year": first, "last_year": last, "url": "/grands-prix/" + gid + "/"})
		edOut := make([]any, 0, len(eds))
		for _, r := range eds {
			edOut = append(edOut, map[string]any{"year": r["year"], "round": r["round"], "circuit": r["circuit"],
				"circuit_id": r["circuit_id"], "date": r["date"], "winner": r["winner"], "pole": r["pole"], "url": r["url"]})
		}
		b.addPage("grand_prix", "grands-prix/"+gid+"/", fmt.Sprint(prof["full_name"]), fmt.Sprintf("History, winners and editions of the %s.", prof["full_name"]),
			map[string]any{"grand_prix": prof, "stats": stats, "editions": edOut,
				"breadcrumbs": crumbs(crumb("Grands Prix", "/grands-prix/"), crumb(fmt.Sprint(prof["full_name"]), "/grands-prix/"+gid+"/"))}, "")
	}
	b.addPage("grands_prix", "grands-prix/", "Grands Prix", fmt.Sprintf("All %d Grands Prix in the F1DB dataset.", len(b.gpRows)), map[string]any{"grands_prix": b.gpRows}, "")
}

func byPosIntKey(p *int) int {
	if p == nil {
		return 99
	}
	return *p
}
func orderKey(order int, p *int) int {
	if order != 0 {
		return order
	}
	return byPosIntKey(p)
}

func (b *Builder) buildRaces() {
	b.buildRacesRange(0, len(b.races), true)
}

func (b *Builder) buildRacesRange(start, end int, addIndex bool) {
	seasonIndex := make([]any, 0, len(b.seasons))
	for si := len(b.seasons) - 1; si >= 0; si-- {
		s := b.seasons[si]
		races := make([]any, 0, len(b.racesByYear[s.Year]))
		for _, r := range b.racesByYear[s.Year] {
			rs := b.raceSummaries[r.ID]
			races = append(races, map[string]any{"round": rs["round"], "grand_prix": rs["grand_prix"], "grand_prix_id": rs["grand_prix_id"],
				"circuit": rs["circuit"], "date": rs["date"], "winner": rs["winner"], "url": rs["url"], "has_results": rs["has_results"]})
		}
		seasonIndex = append(seasonIndex, map[string]any{"year": s.Year, "url": fmt.Sprintf("/seasons/%d/", s.Year), "races": races})
	}
	if addIndex {
		b.addPage("races", "races/", "Races", fmt.Sprintf("All %d race weekends in the F1DB dataset, grouped by season.", len(b.races)),
			map[string]any{"seasons": seasonIndex}, "")
	}
	for ri := start; ri < end; ri++ {
		r := b.races[ri]
		y, rnd := r.Year, r.Round
		slug := fmt.Sprintf("%d-%02d-%s", y, rnd, r.GrandPrixID)
		cid, gid := r.CircuitID, r.GrandPrixID
		rr := append([]RaceResult(nil), r.RaceResults...)
		sort.SliceStable(rr, func(i, j int) bool {
			return orderKey(rr[i].PositionDisplayOrder, rr[i].PositionNumber) < orderKey(rr[j].PositionDisplayOrder, rr[j].PositionNumber)
		})
		results := make([]any, 0, len(rr))
		for i := range rr {
			x := &rr[i]
			results = append(results, map[string]any{"position": posText(x.PositionText, x.PositionNumber), "driver": b.dname(x.DriverID),
				"driver_id": x.DriverID, "constructor": b.cname(x.ConstructorID), "constructor_id": x.ConstructorID,
				"engine": func() string {
					if x.EngineManufacturerID != nil {
						return b.emName(*x.EngineManufacturerID)
					}
					return ""
				}(),
				"tyre": func() string {
					if x.TyreManufacturerID != nil {
						return b.tmName(*x.TyreManufacturerID)
					}
					return ""
				}(),
				"laps": intVal(x.Laps), "time": strVal(x.Time), "gap": strVal(x.Gap), "interval": strVal(x.Interval),
				"retired": strVal(x.ReasonRetired), "points": x.Points, "grid": strVal(x.GridPositionText),
				"qualifying_position": strVal(x.QualificationPositionText), "positions_gained": intVal(x.PositionsGained),
				"fastest_lap": boolVal(x.FastestLap), "driver_of_the_day": boolVal(x.DriverOfTheDay), "grand_slam": boolVal(x.GrandSlam),
				"shared_car": boolVal(x.SharedCar), "url": "/drivers/" + x.DriverID + "/"})
		}
		qr := append([]QualifyingResult(nil), r.QualifyingResults...)
		sort.SliceStable(qr, func(i, j int) bool {
			return orderKey(qr[i].PositionDisplayOrder, qr[i].PositionNumber) < orderKey(qr[j].PositionDisplayOrder, qr[j].PositionNumber)
		})
		qualifying := make([]any, 0, len(qr))
		for i := range qr {
			x := &qr[i]
			qualifying = append(qualifying, map[string]any{"position": posText(x.PositionText, x.PositionNumber), "driver": b.dname(x.DriverID),
				"driver_id": x.DriverID, "constructor": b.cname(x.ConstructorID), "constructor_id": x.ConstructorID,
				"q1": strVal(x.Q1), "q2": strVal(x.Q2), "q3": strVal(x.Q3), "time": strVal(x.Time), "gap": strVal(x.Gap),
				"laps": intVal(x.Laps), "url": "/drivers/" + x.DriverID + "/"})
		}
		sr := append([]SprintResult(nil), r.SprintRaceResults...)
		sort.SliceStable(sr, func(i, j int) bool {
			return orderKey(sr[i].PositionDisplayOrder, sr[i].PositionNumber) < orderKey(sr[j].PositionDisplayOrder, sr[j].PositionNumber)
		})
		sprint := make([]any, 0, len(sr))
		for i := range sr {
			x := &sr[i]
			sprint = append(sprint, map[string]any{"position": posText(x.PositionText, x.PositionNumber), "driver": b.dname(x.DriverID),
				"driver_id": x.DriverID, "constructor": b.cname(x.ConstructorID), "constructor_id": x.ConstructorID,
				"laps": intVal(x.Laps), "time": strVal(x.Time), "gap": strVal(x.Gap), "points": x.Points, "url": "/drivers/" + x.DriverID + "/"})
		}
		gr := append([]GridPosition(nil), r.StartingGridPositions...)
		sort.SliceStable(gr, func(i, j int) bool {
			return orderKey(gr[i].PositionDisplayOrder, gr[i].PositionNumber) < orderKey(gr[j].PositionDisplayOrder, gr[j].PositionNumber)
		})
		grid := make([]any, 0, len(gr))
		for i := range gr {
			x := &gr[i]
			grid = append(grid, map[string]any{"position": posText(x.PositionText, x.PositionNumber), "driver": b.dname(x.DriverID),
				"driver_id": x.DriverID, "constructor": b.cname(x.ConstructorID), "constructor_id": x.ConstructorID,
				"qualifying_position": strVal(x.QualificationPositionText), "time": strVal(x.Time), "penalty": x.GridPenalty,
				"url": "/drivers/" + x.DriverID + "/"})
		}
		fl := append([]FastestLap(nil), r.FastestLaps...)
		sort.SliceStable(fl, func(i, j int) bool {
			return orderKey(fl[i].PositionDisplayOrder, fl[i].PositionNumber) < orderKey(fl[j].PositionDisplayOrder, fl[j].PositionNumber)
		})
		fastest := make([]any, 0, len(fl))
		for i := range fl {
			x := &fl[i]
			fastest = append(fastest, map[string]any{"position": posText(x.PositionText, x.PositionNumber), "driver": b.dname(x.DriverID),
				"driver_id": x.DriverID, "constructor": b.cname(x.ConstructorID), "constructor_id": x.ConstructorID,
				"lap": intVal(x.Lap), "time": strVal(x.Time), "gap": strVal(x.Gap), "url": "/drivers/" + x.DriverID + "/"})
		}
		ps := append([]PitStop(nil), r.PitStops...)
		sort.SliceStable(ps, func(i, j int) bool {
			ti, tj := ps[i].TimeMillis, ps[j].TimeMillis
			if (ti == nil) != (tj == nil) {
				return tj == nil
			}
			if ti != nil && tj != nil && *ti != *tj {
				return *ti < *tj
			}
			return ps[i].DriverID < ps[j].DriverID
		})
		pitRows := make([]any, 0, len(ps))
		for i := range ps {
			x := &ps[i]
			pitRows = append(pitRows, map[string]any{"driver": b.dname(x.DriverID), "driver_id": x.DriverID,
				"constructor": b.cname(x.ConstructorID), "constructor_id": x.ConstructorID, "stop": intVal(x.Stop),
				"lap": intVal(x.Lap), "time": strVal(x.Time), "time_ms": intVal(x.TimeMillis), "url": "/drivers/" + x.DriverID + "/"})
		}
		var fastestPit any = nil
		drvSet := map[string]bool{}
		for i := range ps {
			drvSet[ps[i].DriverID] = true
		}
		if len(pitRows) > 0 {
			fastestPit = pitRows[0]
		}
		pitSummary := map[string]any{"total": len(pitRows), "drivers": len(drvSet), "fastest": fastestPit}
		rst := append([]DriverStanding(nil), r.DriverStandings...)
		sort.SliceStable(rst, func(i, j int) bool {
			return orderKey(rst[i].PositionDisplayOrder, rst[i].PositionNumber) < orderKey(rst[j].PositionDisplayOrder, rst[j].PositionNumber)
		})
		ds := make([]any, 0, len(rst))
		for i := range rst {
			x := &rst[i]
			ds = append(ds, map[string]any{"position": orderKey(x.PositionDisplayOrder, x.PositionNumber), "driver": b.dname(x.DriverID),
				"driver_id": x.DriverID, "points": x.Points, "championship_won": boolVal(x.ChampionshipWon), "url": "/drivers/" + x.DriverID + "/"})
		}
		cst := append([]ConstructorStanding(nil), r.ConstructorStandings...)
		sort.SliceStable(cst, func(i, j int) bool {
			return orderKey(cst[i].PositionDisplayOrder, cst[i].PositionNumber) < orderKey(cst[j].PositionDisplayOrder, cst[j].PositionNumber)
		})
		cs := make([]any, 0, len(cst))
		for i := range cst {
			x := &cst[i]
			cs = append(cs, map[string]any{"position": orderKey(x.PositionDisplayOrder, x.PositionNumber), "constructor": b.cname(x.ConstructorID),
				"constructor_id": x.ConstructorID, "engine": func() string {
					if x.EngineManufacturerID != nil {
						return b.emName(*x.EngineManufacturerID)
					}
					return ""
				}(),
				"points": x.Points, "championship_won": boolVal(x.ChampionshipWon), "url": "/constructors/" + x.ConstructorID + "/"})
		}
		dotd := make([]any, 0, len(r.DriverOfTheDayResults))
		for i := range r.DriverOfTheDayResults {
			x := &r.DriverOfTheDayResults[i]
			dotd = append(dotd, map[string]any{"driver": b.dname(x.DriverID), "driver_id": x.DriverID, "percentage": floatVal(x.Percentage)})
		}
		official := ""
		if r.OfficialName != nil {
			official = *r.OfficialName
		}
		if official == "" {
			official = b.gpName(gid)
		}
		var qf any = nil
		if r.QualifyingFormat != nil {
			qf = *r.QualifyingFormat
		}
		raceMap := map[string]any{"slug": slug, "year": y, "round": rnd, "id": r.ID, "grand_prix": b.gpName(gid),
			"grand_prix_id": gid, "official_name": official, "date": r.Date, "time": strVal(r.Time),
			"circuit": b.circuitName(cid), "circuit_id": cid, "circuit_layout": strVal(r.CircuitLayoutID),
			"country": func() string {
				if c, ok := b.circuits[cid]; ok {
					return b.countryName(c.CountryID)
				}
				return ""
			}(),
			"laps": intVal(r.Laps), "course_length": floatVal(r.CourseLength), "distance": floatVal(r.Distance),
			"turns": intVal(r.Turns), "qualifying_format": qf, "has_results": len(r.RaceResults) > 0,
			"has_sprint": len(r.SprintRaceResults) > 0, "url": "/races/" + slug + "/"}
		rs := b.raceSummaries[r.ID]
		jsonld := escJSONLD(obj("@context", "https://schema.org", "@type", "SportsEvent", "name", official, "startDate", r.Date,
			"location", map[string]any{"@type": "Place", "name": b.circuitName(cid)}, "url", "/races/"+slug+"/"))
		b.addPage("race", "races/"+slug+"/", fmt.Sprintf("%s %d", rs["grand_prix"], y),
			fmt.Sprintf("Race weekend results, qualifying, pit stops and standings for the %d %s.", y, b.gpName(gid)), map[string]any{
				"race": raceMap, "results": results, "qualifying": qualifying, "sprint": sprint, "grid": grid, "fastest_laps": fastest,
				"pit_stops": map[string]any{"summary": pitSummary, "rows": pitRows}, "driver_standings": ds, "constructor_standings": cs,
				"driver_of_the_day": dotd,
				"breadcrumbs":       crumbs(crumb("Races", "/races/"), crumb(strconv.Itoa(y), fmt.Sprintf("/seasons/%d/", y)), crumb(fmt.Sprintf("%s %d", rs["grand_prix"], y), "/races/"+slug+"/")),
				"jsonld":            jsonld}, "")
	}
}

func strValOr(p *string) string {
	if p == nil {
		return ""
	}
	return *p
}

func titleCase(s string) string {
	if s == "" {
		return ""
	}
	lower := strings.ToLower(strings.ReplaceAll(s, "_", " "))
	// ASCII capitalise first letter of each word without deprecated strings.Title.
	words := strings.Fields(lower)
	for i, w := range words {
		if w != "" {
			words[i] = strings.ToUpper(w[:1]) + w[1:]
		}
	}
	return strings.Join(words, " ")
}

func (b *Builder) buildEngines() {
	ids := make([]string, 0, len(b.engines))
	for id := range b.engines {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	for _, eid := range ids {
		x := b.engines[eid]
		emName := b.emName(x.EngineManufacturer)
		full := x.FullName
		if full == "" {
			full = x.Name
		}
		prof := map[string]any{"id": eid, "name": x.Name, "full_name": full, "manufacturer": emName,
			"manufacturer_id": x.EngineManufacturer, "capacity": floatVal(x.Capacity), "configuration": strVal(x.Configuration),
			"aspiration": titleCase(strValOr(x.Aspiration)), "url": "/engines/" + eid + "/"}
		sib := make([]any, 0)
		for _, e2id := range ids {
			e2 := b.engines[e2id]
			if e2.EngineManufacturer == x.EngineManufacturer && e2id != eid {
				f := e2.FullName
				if f == "" {
					f = e2.Name
				}
				sib = append(sib, map[string]any{"id": e2id, "full_name": f, "url": "/engines/" + e2id + "/"})
			}
		}
		b.engineRows = append(b.engineRows, map[string]any{"id": eid, "name": x.Name, "full_name": full, "manufacturer": emName,
			"manufacturer_id": x.EngineManufacturer, "capacity": floatVal(x.Capacity), "configuration": strVal(x.Configuration),
			"aspiration": prof["aspiration"], "url": "/engines/" + eid + "/"})
		ms := make([]any, 0)
		years := make([]int, 0)
		for y := range b.emYearStats[x.EngineManufacturer] {
			years = append(years, y)
		}
		sort.Sort(sort.Reverse(sort.IntSlice(years)))
		for _, y := range years {
			st := b.emYearStats[x.EngineManufacturer][y]
			ms = append(ms, map[string]any{"year": y, "position": posText(st.PositionText, st.PositionNumber), "points": st.TotalPoints, "wins": st.TotalRaceWins})
		}
		b.addPage("engine", "engines/"+eid+"/", full, fmt.Sprintf("Specifications and manufacturer details for the %s engine.", full),
			map[string]any{"engine": prof, "manufacturer_url": "/engine-manufacturers/" + x.EngineManufacturer + "/",
				"sibling_engines": sib, "manufacturer_seasons": ms,
				"breadcrumbs": crumbs(crumb("Engines", "/engines/"), crumb(full, "/engines/"+eid+"/"))}, "")
	}
	b.addPage("engines", "engines/", "Engines", fmt.Sprintf("All %d engines in the F1DB dataset.", len(b.engineRows)), map[string]any{"engines": b.engineRows}, "")
}

func (b *Builder) buildManufacturers() {
	ids := make([]string, 0, len(b.emfs))
	for id := range b.emfs {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	for _, mid := range ids {
		x := b.emfs[mid]
		full := x.FullName
		if full == "" {
			full = x.Name
		}
		prof := map[string]any{"id": mid, "name": x.Name, "full_name": full, "country": b.countryName(x.CountryID), "url": "/engine-manufacturers/" + mid + "/"}
		stats := map[string]any{"entries": x.TotalRaceEntries, "starts": x.TotalRaceStarts, "wins": x.TotalRaceWins,
			"podiums": x.TotalPodiums, "poles": x.TotalPolePositions, "fastest_laps": x.TotalFastestLaps,
			"sprint_starts": x.TotalSprintRaceStarts, "sprint_wins": x.TotalSprintRaceWins,
			"best_championship_position": intVal(x.BestChampionshipPosition), "best_race_result": intVal(x.BestRaceResult),
			"championships": x.TotalChampionshipWins, "points": x.TotalPoints, "laps": x.TotalRaceLaps, "one_two_finishes": x.Total1And2Finishes}
		sl := make([]any, 0)
		years := make([]int, 0)
		for y := range b.emYearStats[mid] {
			years = append(years, y)
		}
		sort.Ints(years)
		champs := make([]any, 0)
		for _, y := range years {
			st := b.emYearStats[mid][y]
			pos := posText(st.PositionText, st.PositionNumber)
			sl = append(sl, map[string]any{"year": y, "position": pos, "points": st.TotalPoints, "wins": st.TotalRaceWins,
				"podiums": st.TotalPodiums, "starts": st.TotalRaceStarts, "url": fmt.Sprintf("/seasons/%d/", y)})
			if fmt.Sprint(pos) == "1" {
				champs = append(champs, y)
			}
		}
		engList := make([]any, 0)
		for _, e := range b.engineRows {
			if e["manufacturer_id"] == mid {
				engList = append(engList, e)
			}
		}
		b.emRows = append(b.emRows, map[string]any{"id": mid, "name": x.Name, "country": prof["country"],
			"championships": x.TotalChampionshipWins, "wins": x.TotalRaceWins, "podiums": x.TotalPodiums,
			"starts": x.TotalRaceStarts, "points": x.TotalPoints, "url": "/engine-manufacturers/" + mid + "/"})
		b.addPage("engine_manufacturer", "engine-manufacturers/"+mid+"/", x.Name,
			fmt.Sprintf("Statistics, championship history and seasons of %s as a engine manufacturer.", x.Name), map[string]any{
				"manufacturer": prof, "stats": stats, "seasons": sl, "championships": champs, "engines": engList,
				"breadcrumbs": crumbs(crumb("Engine manufacturers", "/engine-manufacturers/"), crumb(x.Name, "/engine-manufacturers/"+mid+"/"))}, "")
	}
	b.addPage("engine_manufacturers", "engine-manufacturers/", "Engine manufacturers",
		fmt.Sprintf("All %d engine manufacturers in the F1DB dataset.", len(b.emRows)), map[string]any{"engine_manufacturers": b.emRows,
			"breadcrumbs": crumbs(crumb("Engine manufacturers", "/engine-manufacturers/"))}, "")

	tids := make([]string, 0, len(b.tmfs))
	for id := range b.tmfs {
		tids = append(tids, id)
	}
	sort.Strings(tids)
	for _, mid := range tids {
		x := b.tmfs[mid]
		prof := map[string]any{"id": mid, "name": x.Name, "full_name": x.Name, "country": b.countryName(x.CountryID), "url": "/tyre-manufacturers/" + mid + "/"}
		stats := map[string]any{"entries": x.TotalRaceEntries, "starts": x.TotalRaceStarts, "wins": x.TotalRaceWins,
			"podiums": x.TotalPodiums, "poles": x.TotalPolePositions, "fastest_laps": x.TotalFastestLaps,
			"sprint_starts": x.TotalSprintRaceStarts, "sprint_wins": x.TotalSprintRaceWins,
			"best_championship_position": intVal(x.BestChampionshipPosition), "best_race_result": intVal(x.BestRaceResult),
			"points": 0, "laps": x.TotalRaceLaps}
		sl := make([]any, 0)
		years := make([]int, 0)
		for y := range b.tmYearStats[mid] {
			years = append(years, y)
		}
		sort.Ints(years)
		champs := make([]any, 0)
		for _, y := range years {
			st := b.tmYearStats[mid][y]
			sl = append(sl, map[string]any{"year": y, "position": nil, "points": st.TotalPoints, "wins": st.TotalRaceWins,
				"podiums": st.TotalPodiums, "starts": st.TotalRaceStarts, "url": fmt.Sprintf("/seasons/%d/", y)})
		}
		b.tmRows = append(b.tmRows, map[string]any{"id": mid, "name": x.Name, "country": prof["country"],
			"championships": 0, "wins": x.TotalRaceWins, "podiums": x.TotalPodiums, "starts": x.TotalRaceStarts,
			"points": 0, "url": "/tyre-manufacturers/" + mid + "/"})
		b.addPage("tyre_manufacturer", "tyre-manufacturers/"+mid+"/", x.Name,
			fmt.Sprintf("Statistics, championship history and seasons of %s as a tyre manufacturer.", x.Name), map[string]any{
				"manufacturer": prof, "stats": stats, "seasons": sl, "championships": champs,
				"breadcrumbs": crumbs(crumb("Tyre manufacturers", "/tyre-manufacturers/"), crumb(x.Name, "/tyre-manufacturers/"+mid+"/"))}, "")
	}
	b.addPage("tyre_manufacturers", "tyre-manufacturers/", "Tyre manufacturers",
		fmt.Sprintf("All %d tyre manufacturers in the F1DB dataset.", len(b.tmRows)), map[string]any{"tyre_manufacturers": b.tmRows,
			"breadcrumbs": crumbs(crumb("Tyre manufacturers", "/tyre-manufacturers/"))}, "")
}

func strValAny(v any) string {
	if v == nil {
		return ""
	}
	switch x := v.(type) {
	case string:
		return x
	case int:
		return strconv.Itoa(x)
	case float64:
		if x == float64(int64(x)) {
			return strconv.FormatInt(int64(x), 10)
		}
		return strconv.FormatFloat(x, 'f', -1, 64)
	case bool:
		return strconv.FormatBool(x)
	default:
		return fmt.Sprint(x)
	}
}

func (b *Builder) addEntry(kind, title, subtitle, url, keywords string) {
	b.entries = append(b.entries, map[string]any{"kind": kind, "title": title, "subtitle": subtitle, "url": url, "keywords": keywords})
}

func (b *Builder) buildRecordsSearch() {
	b.addPage("records", "records/", "All-time records", "All-time Formula One records derived from the authentic F1DB dataset.", map[string]any{
		"driver_leaders": b.dl, "constructor_leaders": b.cl, "engine_leaders": b.el, "release": b.release,
		"breadcrumbs": crumbs(crumb("Records", "/records/"))}, "")
	entryCount := len(b.data.Drivers) + len(b.data.Constructors) + len(b.data.Circuits) + len(b.data.GrandsPrix) +
		len(b.data.Seasons) + len(b.data.Races) + len(b.data.Engines) + len(b.data.EngineManufacturers) + len(b.data.TyreManufacturers)
	b.addPage("search", "search/", "Search", "Search drivers, constructors, circuits, Grands Prix, seasons and races in the F1DB catalogue.", map[string]any{
		"entry_count": entryCount, "breadcrumbs": crumbs(crumb("Search", "/search/"))}, "")

	for _, r := range b.driverRows {
		parts := []string{}
		if nat, _ := r["nationality"].(string); nat != "" {
			parts = append(parts, nat)
		}
		if c, _ := r["championships"].(int); c > 0 {
			parts = append(parts, fmt.Sprintf("%d titles", c))
		}
		if w, _ := r["wins"].(int); w > 0 {
			parts = append(parts, fmt.Sprintf("%d wins", w))
		}
		kw := strings.TrimSpace(fmt.Sprint(r["id"]) + " " + strValAny(r["abbreviation"]))
		b.addEntry("driver", strValAny(r["name"]), strings.Join(parts, " · "), strValAny(r["url"]), kw)
	}
	for _, r := range b.constructorRows {
		b.addEntry("constructor", strValAny(r["name"]), strValAny(r["country"]), strValAny(r["url"]), strValAny(r["id"]))
	}
	for _, r := range b.circuitRows {
		parts := []string{}
		if p := strValAny(r["place"]); p != "" {
			parts = append(parts, p)
		}
		if c := strValAny(r["country"]); c != "" {
			parts = append(parts, c)
		}
		b.addEntry("circuit", strValAny(r["full_name"]), strings.Join(parts, " · "), strValAny(r["url"]), strValAny(r["id"]))
	}
	for _, r := range b.gpRows {
		b.addEntry("grand_prix", strValAny(r["full_name"]), strValAny(r["country"]), strValAny(r["url"]), strValAny(r["id"]))
	}
	for _, s := range b.seasons {
		ch, _ := b.seasonChampion(s)
		chs := "n/a"
		if ch != nil {
			chs = fmt.Sprint(ch)
		}
		b.addEntry("season", fmt.Sprintf("%d season", s.Year), "Champion: "+chs, fmt.Sprintf("/seasons/%d/", s.Year), strconv.Itoa(s.Year))
	}
	for _, r := range b.races {
		rs := b.raceSummaries[r.ID]
		parts := []string{}
		if c := strValAny(rs["circuit"]); c != "" {
			parts = append(parts, c)
		}
		if d := strValAny(rs["date"]); d != "" {
			parts = append(parts, d)
		}
		kw := fmt.Sprintf("%s round %d %s", strValAny(rs["slug"]), r.Round, r.GrandPrixID)
		b.addEntry("race", fmt.Sprintf("%s %d", strValAny(rs["grand_prix"]), r.Year), strings.Join(parts, " · "), strValAny(rs["url"]), kw)
	}
	for _, r := range b.engineRows {
		b.addEntry("engine", strValAny(r["full_name"]), strValAny(r["manufacturer"]), strValAny(r["url"]), strValAny(r["id"]))
	}
	for _, p := range b.pages {
		if p.Kind == "engine_manufacturer" {
			prof := p.Rich["manufacturer"].(map[string]any)
			b.addEntry("engine_manufacturer", strValAny(prof["name"]), "Engine manufacturer", fmt.Sprintf("/engine-manufacturers/%s/", strValAny(prof["id"])), strValAny(prof["id"]))
		} else if p.Kind == "tyre_manufacturer" {
			prof := p.Rich["manufacturer"].(map[string]any)
			b.addEntry("tyre_manufacturer", strValAny(prof["name"]), "Tyre manufacturer", fmt.Sprintf("/tyre-manufacturers/%s/", strValAny(prof["id"])), strValAny(prof["id"]))
		}
	}
	sort.SliceStable(b.entries, func(i, j int) bool {
		ei, ej := b.entries[i].(map[string]any), b.entries[j].(map[string]any)
		ki, kj := strValAny(ei["kind"]), strValAny(ej["kind"])
		if ki != kj {
			return ki < kj
		}
		ti, tj := strValAny(ei["title"]), strValAny(ej["title"])
		return ti < tj
	})
}

func compactContext(kind string, d map[string]any) map[string]any {
	base := map[string]any{"kind": kind, "jsonld": d["jsonld"]}
	for _, k := range []string{"title", "description", "path", "breadcrumbs", "active_nav"} {
		if v, ok := d[k]; ok {
			base[k] = v
		}
	}
	switch kind {
	case "home":
		base["release"] = d["release"]
		base["c"] = d["counts"]
		years := d["years"].([]any)
		base["y0"] = years[0]
		base["y1"] = years[1]
		base["latest"] = d["latest"]
		base["dl"] = d["driver_leaders"]
		base["cl"] = d["constructor_leaders"]
		base["el"] = d["engine_leaders"]
		base["recent"] = d["recent_races"]
		base["calendar"] = d["latest_races"]
	case "seasons":
		base["rows"] = d["seasons"]
	case "standings_index":
		base["rows"] = d["seasons"]
	case "season":
		base["year"] = d["year"]
		base["champion"] = d["champion"]
		base["cc"] = d["constructor_champion"]
		base["ds"] = d["driver_standings"]
		base["cs"] = d["constructor_standings"]
		base["calendar"] = d["calendar"]
		base["entrants"] = d["entrants"]
		base["stats"] = d["stats"]
		base["standings_url"] = d["standings_url"]
	case "standings":
		base["year"] = d["year"]
		base["ds"] = d["driver_standings"]
		base["cs"] = d["constructor_standings"]
		base["source_note"] = d["source_note"]
	case "drivers", "constructors", "circuits", "grands_prix", "engines":
		base["rows"] = d[kind]
	case "driver":
		base["driver"] = d["driver"]
		base["stats"] = d["stats"]
		base["seasons"] = d["seasons"]
		base["championships"] = d["championships"]
		base["wins"] = d["wins"]
	case "constructor":
		base["constructor"] = d["constructor"]
		base["stats"] = d["stats"]
		base["seasons"] = d["seasons"]
		base["championships"] = d["championships"]
		base["drivers"] = d["drivers"]
		base["wins"] = d["wins"]
	case "circuit":
		base["circuit"] = d["circuit"]
		base["stats"] = d["stats"]
		base["layouts"] = d["layouts"]
		base["races"] = d["races"]
	case "grand_prix":
		base["gp"] = d["grand_prix"]
		base["stats"] = d["stats"]
		base["editions"] = d["editions"]
	case "races":
		base["seasons"] = d["seasons"]
	case "race":
		base["race"] = d["race"]
		base["results"] = d["results"]
		base["qualifying"] = d["qualifying"]
		base["sprint"] = d["sprint"]
		base["grid"] = d["grid"]
		base["fastest"] = d["fastest_laps"]
		base["pits"] = d["pit_stops"]
		base["ds"] = d["driver_standings"]
		base["cs"] = d["constructor_standings"]
		base["dotd"] = d["driver_of_the_day"]
	case "engine":
		base["engine"] = d["engine"]
		base["manufacturer_url"] = d["manufacturer_url"]
		base["sibling_engines"] = d["sibling_engines"]
		base["manufacturer_seasons"] = d["manufacturer_seasons"]
	case "engine_manufacturers", "tyre_manufacturers":
		base["rows"] = d[kind]
	case "engine_manufacturer", "tyre_manufacturer":
		base["manufacturer"] = d["manufacturer"]
		base["stats"] = d["stats"]
		base["seasons"] = d["seasons"]
		base["championships"] = d["championships"]
		if v, ok := d["engines"]; ok {
			base["engines"] = v
		}
	case "records":
		base["dl"] = d["driver_leaders"]
		base["cl"] = d["constructor_leaders"]
		base["el"] = d["engine_leaders"]
		base["release"] = d["release"]
	case "search":
		base["entry_count"] = d["entry_count"]
	}
	return base
}

type trackedEntry struct {
	Name     string `json:"name"`
	Title    string `json:"title"`
	Template string `json:"template"`
}

type prepStamp struct {
	Version     int    `json:"version"`
	Mode        string `json:"mode"`
	Release     string `json:"release"`
	DataSize    int64  `json:"data_size"`
	DataModTime int64  `json:"data_mtime_ns"`
	Pages       int    `json:"pages"`
	Entries     int    `json:"entries"`
}

const baseURL = "https://nift-experiments.github.io/f1db-catalogue"

func emitExtras(root string, entries []byte, routes []string) error {
	pubDir := filepath.Join(root, "public")
	if _, err := writeIfChanged(filepath.Join(pubDir, "search", "index.json"), entries); err != nil {
		return err
	}
	var xml strings.Builder
	xml.WriteString("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n")
	xml.WriteString("<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n")
	for _, r := range routes {
		xml.WriteString("<url><loc>")
		xml.WriteString(baseURL)
		xml.WriteString(r)
		xml.WriteString("</loc><changefreq>monthly</changefreq></url>\n")
	}
	xml.WriteString("</urlset>\n")
	if _, err := writeIfChanged(filepath.Join(pubDir, "sitemap.xml"), []byte(xml.String())); err != nil {
		return err
	}
	robots := fmt.Sprintf("User-agent: *\nAllow: /\nSitemap: %s/sitemap.xml\n", baseURL)
	_, err := writeIfChanged(filepath.Join(pubDir, "robots.txt"), []byte(robots))
	return err
}

func mustJSON(v any) []byte {
	b, err := marshalAPI.Marshal(v)
	if err != nil {
		panic(err)
	}
	return b
}

func main() {
	start := time.Now()
	dataPath := flag.String("data", "", "path to f1db.json")
	mode := flag.String("mode", "faithful", "faithful or agent")
	release := flag.String("release", "v2026.23.0", "dataset release")
	outDir := flag.String("out", "generated", "generated output directory")
	staging := flag.Bool("staging", false, "write comparison snapshot without modifying content/tracked registry")
	flag.Parse()
	if *dataPath == "" {
		fmt.Fprintln(os.Stderr, "--data is required")
		os.Exit(2)
	}
	root, _ := os.Getwd()
	debug.SetGCPercent(-1)
	if os.Getenv("F1DBPREP_UNSORTED") == "1" {
		marshalAPI = fastUnsorted
	}
	outPath := *outDir
	if !filepath.IsAbs(outPath) {
		outPath = filepath.Join(root, outPath)
	}
	stampPath := filepath.Join(outPath, ".prepare-stamp.json")
	if !*staging && os.Getenv("F1DBPREP_PROFILE") != "1" {
		if fi, err := os.Stat(*dataPath); err == nil {
			if sb, err := os.ReadFile(stampPath); err == nil {
				var ps prepStamp
				if stdjson.Unmarshal(sb, &ps) == nil && ps.Version == 1 && ps.Mode == *mode && ps.Release == *release &&
					ps.DataSize == fi.Size() && ps.DataModTime == fi.ModTime().UnixNano() {
					ctxDir := filepath.Join(outPath, "ctx")
					ctxCount := 0
					if desks, err := os.ReadDir(ctxDir); err == nil {
						for _, e := range desks {
							if strings.HasSuffix(e.Name(), ".json") {
								ctxCount++
							}
						}
						_, e2 := os.Stat(filepath.Join(root, ".nift", "tracked.json"))
						entriesBytes, e3 := os.ReadFile(filepath.Join(outPath, "search-entries.json"))
						routesBytes, e4 := os.ReadFile(filepath.Join(outPath, "routes.json"))
						var routes []string
						if e2 == nil && e3 == nil && e4 == nil && ctxCount == ps.Pages && stdjson.Unmarshal(routesBytes, &routes) == nil {
							if emitExtras(root, entriesBytes, routes) == nil {
								changed := map[string]int{"ctx": 0, "content": 0, "meta": 0}
								_, _ = writeIfChanged(filepath.Join(outPath, "prepare-changes.json"), mustJSON(changed))
								fmt.Printf("{\"mode\":%q,\"release\":%q,\"pages\":%d,\"entries\":%d,\"changed\":{\"ctx\":0,\"content\":0,\"meta\":0},\"cached\":true,\"seconds\":%.3f}\n",
									*mode, *release, ps.Pages, ps.Entries, time.Since(start).Seconds())
								return
							}
						}
					}
				}
			}
		}
	}
	raw, err := os.ReadFile(*dataPath)
	if err != nil {
		panic(err)
	}
	defer runtime.KeepAlive(raw)
	tU := time.Now()
	data, derr := decodeData(raw)
	if derr != nil {
		panic(derr)
	}
	tDec := time.Since(tU)
	b := newBuilder(data, *mode, *release, root)
	tB := time.Now()
	pt := func(name string, t time.Time) time.Time {
		if os.Getenv("F1DBPREP_PROFILE") == "1" {
			fmt.Fprintf(os.Stderr, "  %s=%s\n", name, time.Since(t))
		}
		return time.Now()
	}
	tStage := time.Now()
	b.prepareIndexes()
	tStage = pt("prepareIndexes", tStage)
	b.buildLeaderboards()
	tStage = pt("leaderboards", tStage)
	b.buildBaseIndexes()
	tStage = pt("baseIndexes", tStage)
	b.buildCountsAndHome()
	tStage = pt("countsHome", tStage)
	enginePageStart := len(b.pages)
	b.buildEngines()
	enginePages := append([]Page(nil), b.pages[enginePageStart:]...)
	b.pages = b.pages[:enginePageStart]
	tStage = pt("engines", tStage)
	clone := func() *Builder {
		sub := *b
		sub.pages = nil
		sub.entries = nil
		sub.driverRows = nil
		sub.constructorRows = nil
		sub.circuitRows = nil
		sub.gpRows = nil
		sub.emRows = nil
		sub.tmRows = nil
		return &sub
	}
	preFns := []func(*Builder){(*Builder).buildSeasons, (*Builder).buildDrivers, (*Builder).buildConstructors,
		(*Builder).buildCircuits, (*Builder).buildGrandsPrix}
	preBranches := make([]*Builder, len(preFns))
	raceWorkers := runtime.NumCPU()
	if raceWorkers > 8 {
		raceWorkers = 8
	}
	if raceWorkers > len(b.races) {
		raceWorkers = len(b.races)
	}
	if raceWorkers < 1 {
		raceWorkers = 1
	}
	raceBranches := make([]*Builder, raceWorkers)
	var manBranch *Builder
	var bwg sync.WaitGroup
	for i, fn := range preFns {
		bwg.Add(1)
		go func(i int, fn func(*Builder)) {
			defer bwg.Done()
			sub := clone()
			fn(sub)
			preBranches[i] = sub
		}(i, fn)
	}
	for ci := 0; ci < raceWorkers; ci++ {
		lo := ci * len(b.races) / raceWorkers
		hi := (ci + 1) * len(b.races) / raceWorkers
		bwg.Add(1)
		go func(ci, lo, hi int) {
			defer bwg.Done()
			sub := clone()
			sub.buildRacesRange(lo, hi, ci == 0)
			raceBranches[ci] = sub
		}(ci, lo, hi)
	}
	bwg.Add(1)
	go func() {
		defer bwg.Done()
		sub := clone()
		sub.buildManufacturers()
		manBranch = sub
	}()
	bwg.Wait()
	tStage = pt("parallelBuilders", tStage)
	mergeRows := func(sub *Builder) {
		if sub.driverRows != nil {
			b.driverRows = sub.driverRows
		}
		if sub.constructorRows != nil {
			b.constructorRows = sub.constructorRows
		}
		if sub.circuitRows != nil {
			b.circuitRows = sub.circuitRows
		}
		if sub.gpRows != nil {
			b.gpRows = sub.gpRows
		}
		if sub.emRows != nil {
			b.emRows = sub.emRows
		}
		if sub.tmRows != nil {
			b.tmRows = sub.tmRows
		}
	}
	for _, sub := range preBranches {
		b.pages = append(b.pages, sub.pages...)
		mergeRows(sub)
	}
	for _, sub := range raceBranches {
		b.pages = append(b.pages, sub.pages...)
	}
	b.pages = append(b.pages, enginePages...)
	b.pages = append(b.pages, manBranch.pages...)
	mergeRows(manBranch)
	b.buildRecordsSearch()
	tStage = pt("recordsSearch", tStage)
	tBuild := time.Since(tB)

	// active nav computed against stable site nav list
	nav := []any{
		obj("label", "Seasons", "url", "/seasons/"), obj("label", "Drivers", "url", "/drivers/"),
		obj("label", "Constructors", "url", "/constructors/"), obj("label", "Circuits", "url", "/circuits/"),
		obj("label", "Grands Prix", "url", "/grands-prix/"), obj("label", "Races", "url", "/races/"),
		obj("label", "Records", "url", "/records/"), obj("label", "Search", "url", "/search/"),
	}
	for i := range b.pages {
		path := strValAny(b.pages[i].Rich["path"])
		active := ""
		for _, n := range nav {
			u := n.(map[string]any)["url"].(string)
			if strings.HasPrefix(path, u) {
				active = u
				break
			}
		}
		b.pages[i].Rich["active_nav"] = active
	}
	tStage = pt("activeNav", tStage)

	ctxDir := filepath.Join(outPath, "ctx")
	if err := os.MkdirAll(ctxDir, 0o755); err != nil {
		panic(err)
	}
	changed := map[string]int{"ctx": 0, "content": 0, "meta": 0}
	tracked := make([]trackedEntry, 0, len(b.pages))
	newCtx := map[string]bool{}
	type job struct {
		p                    Page
		ctxName, tmpl, title string
	}
	jobs := make([]job, 0, len(b.pages))
	for _, p := range b.pages {
		ctxName := strings.ReplaceAll(p.Name, "/", "__") + ".json"
		newCtx[ctxName] = true
		tmpl := p.Template
		if *mode == "agent" {
			tmpl = "templates/page.html"
		}
		title := strValAny(p.Rich["title"])
		if title == "" {
			title = p.Name
		}
		tracked = append(tracked, trackedEntry{Name: p.Name, Title: title, Template: tmpl})
		jobs = append(jobs, job{p: p, ctxName: ctxName, tmpl: tmpl, title: title})
	}
	type result struct {
		ctx, content bool
		err          error
	}
	results := make(chan result, len(jobs))
	workers := 8
	if *staging {
		workers = 4
	}
	if ws := os.Getenv("F1DBPREP_WRITE_WORKERS"); ws != "" {
		if n, err := strconv.Atoi(ws); err == nil && n > 0 {
			workers = n
		}
	}
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func(start int) {
			defer wg.Done()
			for i := start; i < len(jobs); i += workers {
				j := jobs[i]
				d := j.p.Rich
				if *mode == "agent" {
					d = compactContext(j.p.Kind, d)
				}
				data := mustJSON(d)
				if os.Getenv("F1DBPREP_SKIP_WRITE") == "1" {
					results <- result{true, false, nil}
					continue
				}
				ctxChanged, err := writeIfChangedFast(filepath.Join(ctxDir, j.ctxName), data)
				if err != nil {
					results <- result{err: err}
					continue
				}
				results <- result{ctxChanged, false, nil}
			}
		}(w)
	}
	go func() { wg.Wait(); close(results) }()
	for r := range results {
		if r.err != nil {
			panic(r.err)
		}
		if r.ctx {
			changed["ctx"]++
		}
		if r.content {
			changed["content"]++
		}
	}
	if !*staging {
		// prune stale contexts/content shells
		if entries, err := os.ReadDir(ctxDir); err == nil {
			for _, e := range entries {
				if strings.HasSuffix(e.Name(), ".json") && !newCtx[e.Name()] {
					os.Remove(filepath.Join(ctxDir, e.Name()))
				}
			}
		}
	}
	site := obj("name", "F1DB Historical Catalogue",
		"tagline", "Every season, driver, constructor, circuit and race from the authentic F1DB dataset.",
		"dataset_license", "CC BY 4.0", "dataset_source", "https://github.com/f1db/f1db",
		"nift_version", "4.24.0", "mode", *mode, "base_url", "https://nift-experiments.github.io/f1db-catalogue",
		"nav", nav)
	routes := make([]string, 0, len(b.pages))
	for _, p := range b.pages {
		if p.Name == "/" {
			routes = append(routes, "/")
		} else {
			routes = append(routes, "/"+p.Name)
		}
	}
	meta := map[string][]byte{
		filepath.Join(outPath, "site.json"):           mustJSON(site),
		filepath.Join(outPath, "search-entries.json"): mustJSON(b.entries),
		filepath.Join(outPath, "routes.json"):         mustJSON(routes),
		filepath.Join(outPath, "stats.json"):          []byte(fmt.Sprintf("{\n  \"counts\": %s,\n  \"mode\": %q,\n  \"pages\": %d,\n  \"release\": %q,\n  \"entries\": %d\n}\n", string(mustJSON(b.counts)), *mode, len(b.pages), *release, len(b.entries))),
	}
	if *staging {
		meta[filepath.Join(outPath, "tracked.json")] = mustJSON(map[string]any{"tracked": tracked})
	} else {
		meta[filepath.Join(root, ".nift", "tracked.json")] = mustJSON(map[string]any{"tracked": tracked})
	}
	for path, data := range meta {
		if ok, err := writeIfChanged(path, data); err != nil {
			panic(err)
		} else if ok {
			changed["meta"]++
		}
	}
	_, _ = writeIfChanged(filepath.Join(outPath, "prepare-changes.json"), mustJSON(changed))
	// Also emit the client search index, sitemap and robots.txt as part of the
	// compiled preparation stage so the complete pipeline has no Python stage.
	if !*staging {
		if err := emitExtras(root, mustJSON(b.entries), routes); err != nil {
			panic(err)
		}
		if fi, err := os.Stat(*dataPath); err == nil {
			st := prepStamp{Version: 1, Mode: *mode, Release: *release, DataSize: fi.Size(), DataModTime: fi.ModTime().UnixNano(), Pages: len(b.pages), Entries: len(b.entries)}
			if sb, err := stdjson.Marshal(st); err == nil {
				_, _ = writeIfChanged(stampPath, sb)
			}
		}
	}
	tStage = pt("finalWrites", tStage)
	if os.Getenv("F1DBPREP_PROFILE") == "1" {
		fmt.Fprintf(os.Stderr, "decode=%s build=%s total=%s\n", tDec, tBuild, time.Since(start))
	}
	fmt.Printf("{\"mode\":%q,\"release\":%q,\"pages\":%d,\"entries\":%d,\"changed\":{\"ctx\":%d,\"content\":%d,\"meta\":%d},\"seconds\":%.3f}\n",
		*mode, *release, len(b.pages), len(b.entries), changed["ctx"], changed["content"], changed["meta"], time.Since(start).Seconds())
}
